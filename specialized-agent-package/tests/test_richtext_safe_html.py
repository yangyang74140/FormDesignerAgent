"""Static RichText defaults reject unsafe batches without rewriting input."""
from copy import deepcopy
import unittest

from test_properties import change
from test_rich_number_calculation_conversion import fixture, request
from test_form_field_list import assert_non_executable


class RichTextSafeHTMLTests(unittest.TestCase):
    def rejected(self, value):
        context = fixture()
        original = deepcopy(context)
        items = [change("placeholder", "安全改动"), change("defaultValue", value)]
        before = deepcopy(items)
        result = request(items, context)
        self.assertEqual(result["status"], "unsupported", result)
        self.assertEqual(result["diagnostics"][0]["code"], "RICHTEXT_UNSAFE_HTML", result)
        assert_non_executable(self, result)
        self.assertEqual(context, original)
        self.assertEqual(items, before)

    def test_safe_common_formats_preserve_exact_html(self):
        values = [
            '<DIV title="说明"><h1>标题</h1><p><strong>粗体</strong><em>斜体</em><b>B</b><i>I</i><u>U</u><s>S</s><strike>S</strike><sub>2</sub><sup>3</sup><br/></p></DIV>',
            '<ul><li>甲</li><li>乙</li></ul><ol start="2"><li>丙</li></ol><blockquote><pre><code>&lt;script&gt;仅文本&amp;实体</code></pre></blockquote>',
            '<table style="border-collapse:collapse;border-spacing:0"><caption>表格</caption><colgroup><col span="2" width="100"></colgroup><thead><tr><th colspan="2">表头</th></tr></thead><tbody><tr><td rowspan="2">内容</td><td>值</td></tr></tbody><tfoot><tr><td>总计</td></tr></tfoot></table>',
            '<p style="color:#12AbEf;background-color:rgba(255, 0, 1, 0.5);text-align:center;font-weight:700;font-style:italic;text-decoration:underline line-through;font-family:Arial, sans-serif;font-size:16px;line-height:1.5;vertical-align:middle;white-space:pre-wrap;width:100%;height:auto;margin:0 2px;padding-left:1em;border:1px solid #ccc">格式</p>',
            '<a href="HTTPS://example.com/a%20b?q=内容" target="_blank" rel="noopener noreferrer">链接</a><a href="mailto:user@example.com">邮件</a><a href="tel:+861234">电话</a>',
            '<img src="https://example.com/a.png" alt="图片" width="100" height="200"><hr>',
            '<p title="&lt;img onerror=alert(1)&gt;">&lt;img onerror=alert(1)&gt;</p>',
            '普通文本 &amp; 安全字符',
        ]
        for value in values:
            with self.subTest(value=value):
                result = request([change("defaultValue", value)], fixture())
                self.assertEqual(result["status"], "ready", result)
                self.assertEqual(result["actions"][0]["payload"]["value"], value)

    def test_dangerous_and_malformed_html_reject_whole_batch(self):
        values = [
            '<script>alert(1)</script>', '<ScRiPt>alert(1)</ScRiPt>', '<iframe src="https://a.com"></iframe>',
            '<svg><a href="https://a.com">x</a></svg>', '<math></math>', '<object></object>', '<style>p{color:red}</style>',
            '<p onclick="alert(1)">x</p>', '<img SRC="https://example.com/a" oNeRrOr="x">',
            '<p data-x="x">x</p>', '<p id="x">x</p>', '<p contenteditable="true">x</p>',
            '<p title="x" TITLE="y">x</p>', '<p title=x>x</p>', '<p title>x</p>',
            '<p><b>x</p></b>', '<p>x', '<p/>', '</p>', '<p>x</p junk>', '<p>x</p/>', '<!DOCTYPE html><p>x</p>', '<!-- comment -->', '<?xml x?>', '<![CDATA[x]]>',
            '<a href="javascript:alert(1)">x</a>', '<a href="JaVaScRiPt:alert(1)">x</a>',
            '<a href="jav&#x61;script:alert(1)">x</a>', '<a href="java&#9;script:alert(1)">x</a>',
            '<a href="javascript&colon;alert(1)">x</a>', '<a href="&amp;#106;avascript:alert(1)">x</a>',
            '<a href="//example.com">x</a>', '<a href="/relative">x</a>', '<a href="https:\\example.com">x</a>',
            '<a href="https://example.com/%0aevil">x</a>', '<a href="https://example.com/%253a">x</a>',
            '<a href="https://user:pass@example.com">x</a>', '<a href="http://">x</a>', '<a href="https://a.com" ping="https://b.com">x</a>',
            '<a href="https://a.com" target="frame">x</a>', '<a href="https://a.com" rel="opener">x</a>',
            '<img src="data:image/png;base64,a">', '<img src="blob:https://a.com/id">', '<img src="mailto:x@y.com">', '<img srcset="https://a.com/x 1x">',
            '<p style="background-image:url(https://a.com/x)">x</p>', '<p style="color:expression(alert(1))">x</p>',
            '<p style="color:var(--x)">x</p>', '<p style="c\\6flor:red">x</p>', '<p style="color:r/**/ed">x</p>',
            '<p style="position:fixed">x</p>', '<p style="color:red!important">x</p>', '<p style="color:red;color:blue">x</p>',
            '<p style="@import x">x</p>', '<p style="color:rgb(256,0,0)">x</p>', '<p style="color:rgba(0,0,0,2)">x</p>',
            '<p style="width:calc(100% - 1px)">x</p>', '<p style="font-family:unknown">x</p>', '<p>\x00</p>',
        ]
        for value in values:
            with self.subTest(value=value):
                self.rejected(value)

    def test_copy_and_host_reset_clear_cannot_bypass_validation(self):
        for value in ('<p>安全</p>', '<img src="x" onerror="x">'):
            context = fixture()
            source = deepcopy(context["currentSchema"]["fields"][0])
            source["id"] = "b"
            source["props"]["name"] = "source"
            source["props"]["defaultValue"] = value
            context["currentSchema"]["fields"].append(source)
            context["nodePolicies"]["b"] = deepcopy(context["nodePolicies"]["a"])
            original = deepcopy(context)
            result = request([change("defaultValue", operation="copy", source_node_id="b")], context)
            self.assertEqual(context, original)
            if value.startswith('<p>'):
                self.assertEqual(result["status"], "ready", result)
                self.assertEqual(result["actions"][0]["payload"]["value"], value)
            else:
                self.assertEqual(result["status"], "unsupported", result)
                assert_non_executable(self, result)
        context = fixture()
        definition = context["capabilities"]["components"]["RichText"]["properties"]["defaultValue"]
        definition.update(default='<script>x</script>', clearValue='<script>x</script>', valueSchema={"type": "string"})
        result = request([change("defaultValue", operation="reset")], context)
        self.assertEqual(result["status"], "unsupported", result)
        assert_non_executable(self, result)
        result = request([change("defaultValue", operation="clear")], context)
        self.assertEqual(result["status"], "ready", result)
        self.assertNotIn("value", result["actions"][0]["payload"])
        definition["default"] = ""
        self.assertEqual(request([change("defaultValue", operation="reset")], context)["status"], "ready")

    def test_new_component_props_do_not_gain_html_default_authorization(self):
        from test_component_creation import context_for, field_for, raw
        from test_form_field_list import compile_fields
        for value in ('<p>安全正文</p>', '<script>危险正文</script>'):
            context = context_for('RichText')
            context['capabilities']['components']['RichText']['create']['writableProps'].append('defaultValue')
            context['capabilities']['components']['RichText']['writableProps'].append('defaultValue')
            for result in (compile_fields([field_for('RichText', props={'defaultValue': value})], context),
                           raw('RichText', {'name': 'rich', 'label': '富文本', 'defaultValue': value}, context)):
                self.assertEqual(result['status'], 'unsupported', result)
                assert_non_executable(self, result)

    def test_empty_normalization_never_removes_unsafe_content(self):
        for value in ('', '  ', '<p><br></p>', '<DIV> </DIV>'):
            result = request([change("defaultValue", value)], fixture())
            self.assertEqual(result["status"], "ready", result)
            self.assertEqual(result["actions"][0]["payload"]["value"], "")
        self.rejected('<p><br></p><script></script>')
        self.rejected('<p onclick="x"></p>')


if __name__ == '__main__':
    unittest.main()
