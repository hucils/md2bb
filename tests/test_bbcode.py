"""Run with: python3 -m unittest discover tests"""

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.bbcode import BBCodeConverter
from src.parser import Tokenizer
from src.spec import SpecBuilder, SpecError


def build_spec(text: str):
    with tempfile.NamedTemporaryFile('w', suffix='.spec', delete=False) as fout:
        fout.write(text)
    try:
        return SpecBuilder(fout.name).get_spec()
    finally:
        Path(fout.name).unlink()


class SpecTest(unittest.TestCase):
    def test_regex_can_contain_comment_prefix(self):
        spec = build_spec('%\n# A comment\nHEADING # Another comment\n^#{1,6}[ ]\n')
        self.assertEqual(list(spec.get_tokens())[0], ('HEADING', '^#{1,6}[ ]'))

    def test_missing_section_terminator(self):
        with self.assertRaises(SpecError):
            build_spec('IF\nTHEN\n')

    def test_missing_regex(self):
        with self.assertRaises(SpecError):
            build_spec('%\nNUMBER\n')

    def test_invalid_regex(self):
        with self.assertRaises(SpecError):
            build_spec('%\nNUMBER\n(\\d+\n')

    def test_invalid_keyword(self):
        with self.assertRaises(SpecError):
            build_spec('not a keyword\n%\n')

    def test_example_spec_line_numbers(self):
        spec = SpecBuilder(str(ROOT / 'data' / 'example.spec')).get_spec()
        code = (ROOT / 'data' / 'example.code').read_text()
        tokens = list(Tokenizer(spec).tokenize(code))

        self.assertEqual(tokens[0].name, 'KEYWORD')
        self.assertEqual(tokens[-1].value, 'ENDIF')
        self.assertEqual(tokens[-1].line, 4)


class BBCodeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        spec = SpecBuilder(str(ROOT / 'data' / 'md.spec')).get_spec()
        cls.converter = BBCodeConverter(Tokenizer(spec))

    def check(self, markdown: str, bbcode: str):
        self.assertEqual(self.converter.convert(markdown), bbcode)

    def test_empty(self):
        self.check('', '')
        self.check('\n\n', '')

    def test_headings(self):
        self.check('# One\n## Two\n### Three\n#### Four\n##### Five\n###### Six',
                   '[h1]One[/h1]\n[h2]Two[/h2]\n[h3]Three[/h3]\n[h4]Four[/h4]\n'
                   '[h4]Five[/h4]\n[h4]Six[/h4]\n')

    def test_heading_anchor(self):
        self.check('## Early Life {#early-life}', '[h2|early-life]Early Life[/h2]\n')

    def test_heading_formatting(self):
        self.check('# The *Grey* Wizard', '[h1]The [i]Grey[/i] Wizard[/h1]\n')

    def test_underlined_headings(self):
        self.check('One\n===\n\nTwo\n---', '[h1]One[/h1]\n[h2]Two[/h2]\n')

    def test_not_a_heading(self):
        self.check('#hashtag', '#hashtag\n')

    def test_separator(self):
        self.check('Above\n\n---\n\nBelow', 'Above\n[hr]\nBelow\n')
        self.check('***', '[hr]\n')

    def test_paragraphs(self):
        self.check('One,\ntwo\n\nThree', 'One, two\n\nThree\n')

    def test_line_break(self):
        self.check('One  \ntwo\\\nthree', 'One[br]\ntwo[br]\nthree\n')

    def test_emphasis(self):
        self.check('**b** *i* _i_ ~~s~~ __u__',
                   '[b]b[/b] [i]i[/i] [i]i[/i] [s]s[/s] [u]u[/u]\n')

    def test_nested_emphasis(self):
        self.check('**bold and *italic***', '[b]bold and [i]italic[/i][/b]\n')
        self.check('***both***', '[b][i]both[/i][/b]\n')
        self.check('*italic and **bold***', '[i]italic and [b]bold[/b][/i]\n')

    def test_multiline_emphasis(self):
        self.check('_one\ntwo_', '[i]one two[/i]\n')

    def test_not_emphasis(self):
        self.check('**not bold **', '**not bold **\n')
        self.check('** not bold**', '** not bold**\n')
        self.check('2 * 3 * 4', '2 * 3 * 4\n')
        self.check('snake_case_name', 'snake_case_name\n')

    def test_escapes(self):
        self.check('\\# Not a heading', '# Not a heading\n')
        self.check('\\*not italic\\*', '*not italic*\n')
        self.check('\\`not code\\`', '`not code`\n')

    def test_links(self):
        self.check('[Example](https://example.com/a_b)',
                   '[url:https://example.com/a_b]Example[/url]\n')
        self.check('[Example](www.example.com "Title")',
                   '[url:https://www.example.com]Example[/url]\n')
        self.check('[**Bold** link](https://example.com)',
                   '[url:https://example.com][b]Bold[/b] link[/url]\n')

    def test_bare_links(self):
        self.check('See www.example.com.',
                   'See [url:https://www.example.com]www.example.com[/url].\n')
        self.check('<https://example.com>',
                   '[url:https://example.com]https://example.com[/url]\n')

    def test_code(self):
        self.check('Some `*code*` here', 'Some [code]*code*[/code] here\n')
        self.check('```python\n# Not a heading\n\n  * not a list\n```\nAfter',
                   '[code]\n# Not a heading\n\n  * not a list\n[/code]\nAfter\n')

    def test_unclosed_code_block(self):
        self.check('```\ncode', '[code]\ncode\n[/code]\n')

    def test_quote(self):
        self.check('> One\n> two\n\nAfter', '[quote]One two[/quote]\nAfter\n')

    def test_quote_with_list(self):
        self.check('> * One\n> * Two',
                   '[quote][ul]\n[li]One[/li]\n[li]Two[/li]\n[/ul][/quote]\n')

    def test_list(self):
        self.check('* One\n* Two\n\n* Three',
                   '[ul]\n[li]One[/li]\n[li]Two[/li]\n[li]Three[/li]\n[/ul]\n')
        self.check('1. One\n7. Two', '[ol]\n[li]One[/li]\n[li]Two[/li]\n[/ol]\n')

    def test_nested_list(self):
        self.check('- A\n  - B\n    - C\n  - D\n- E',
                   '[ul]\n[li]A[ul]\n[li]B[ul]\n[li]C[/li]\n[/ul][/li]\n'
                   '[li]D[/li]\n[/ul][/li]\n[li]E[/li]\n[/ul]\n')

    def test_mixed_list(self):
        self.check('1. A\n   * B\n2. C',
                   '[ol]\n[li]A[ul]\n[li]B[/li]\n[/ul][/li]\n[li]C[/li]\n[/ol]\n')

    def test_list_after_other_kind_of_list(self):
        self.check('* A\n\n 1. B\n    1. C\n 1. D',
                   '[ul]\n[li]A[/li]\n[/ul]\n[ol]\n[li]B[ol]\n[li]C[/li]\n[/ol][/li]\n'
                   '[li]D[/li]\n[/ol]\n')

    def test_list_item_formatting_and_continuation(self):
        self.check('* **Name:** Mira\n  of the Vale\n\nAfter',
                   '[ul]\n[li][b]Name:[/b] Mira of the Vale[/li]\n[/ul]\nAfter\n')

    def test_table(self):
        self.check('| Stat | Value |\n|:-----|------:|\n| STR | **18** |\n| DEX | 12 |\n\nAfter',
                   '[table]\n[tr][th]Stat[/th][th]Value[/th][/tr]\n'
                   '[tr][td]STR[/td][td][b]18[/b][/td][/tr]\n'
                   '[tr][td]DEX[/td][td]12[/td][/tr]\n[/table]\nAfter\n')

    def test_table_without_outer_pipes(self):
        self.check('Stat | Value\n--- | ---\nSTR | 18',
                   '[table]\n[tr][th]Stat[/th][th]Value[/th][/tr]\n'
                   '[tr][td]STR[/td][td]18[/td][/tr]\n[/table]\n')

    def test_windows_line_endings(self):
        self.check('# One\r\n\r\nTwo\r\n', '[h1]One[/h1]\nTwo\n')

    def test_example_file_converts(self):
        markdown = (ROOT / 'data' / 'example.md').read_text()
        bbcode = self.converter.convert(markdown)

        self.assertIn('[h1|header-1]Header 1[/h1]', bbcode)
        self.assertEqual(bbcode.count('[ul]'), bbcode.count('[/ul]'))
        self.assertEqual(bbcode.count('[ol]'), bbcode.count('[/ol]'))
        self.assertEqual(bbcode.count('[li]'), bbcode.count('[/li]'))


if __name__ == '__main__':
    unittest.main()
