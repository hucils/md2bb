"""Run with: python3 -m unittest discover tests"""

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.bbcode import BBCodeConverter
from src.markdown import MarkdownConverter
from src.parser import Tokenizer
from src.spec import SpecBuilder


class MarkdownTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        spec = SpecBuilder(str(ROOT / 'data' / 'bbcode.spec')).get_spec()
        cls.converter = MarkdownConverter(Tokenizer(spec))

    def check(self, bbcode: str, markdown: str):
        self.assertEqual(self.converter.convert(bbcode), markdown)

    def test_empty(self):
        self.check('', '')
        self.check('[p][/p]\n[p][/p]', '')

    def test_paragraphs(self):
        self.check('[p]One[/p]\n[p][/p]\n[p]Two  [/p]', 'One\n\nTwo\n')

    def test_headings(self):
        self.check('[h1]One[/h1][h2]Two[/h2][h4]Four[/h4]', '# One\n\n## Two\n\n#### Four\n')

    def test_heading_anchors(self):
        self.check('[h2|early-life]Early Life[/h2]', '## Early Life {#early-life}\n')
        # World Anvil's own anchors are left out
        self.check('[h|273db3dc-df63-4415-b06d-d2828cc1815b]Title[/h]', '# Title\n')

    def test_emphasis(self):
        self.check('[b]b[/b] [i]i[/i] [u]u[/u] [s]s[/s]', '**b** *i* __u__ ~~s~~\n')
        self.check('[i][b]both[/b][/i]', '***both***\n')

    def test_emphasis_spaces_move_outside(self):
        self.check('[p]with [i]his [/i]story[/p]', 'with *his* story\n')
        self.check('[b] [/b]x', ' x\n')

    def test_links(self):
        self.check('[url:https://example.com]Example[/url]', '[Example](https://example.com)\n')
        self.check('[url=https://example.com]Example[/url]', '[Example](https://example.com)\n')
        self.check('[url]https://example.com[/url]', '<https://example.com>\n')
        self.check('[url:Test-person]Test[/url]', '[Test](Test-person)\n')
        self.check('[url:Dude Test-person]Dude Test[/url]',
                   '[Dude Test](<Dude Test-person>)\n')

    def test_mentions_are_kept(self):
        self.check('[p]See @[Quote](Article:1234).[/p]', 'See @[Quote](Article:1234).\n')

    def test_markdown_in_text_is_kept(self):
        self.check('## Plot\n\n**ARC**\n\nA [link](https://a.b/c#d)\\\nB',
                   '## Plot\n\n**ARC**\n\nA [link](https://a.b/c#d)\\\nB\n')

    def test_unknown_tags_are_kept(self):
        self.check('[articletoc]\n[hr]', '[articletoc]\n\n---\n')
        self.assertEqual(self.converter.unknown_tags, {'[articletoc]'})

    def test_quote(self):
        self.check('[quote]Hello[br][br]World|Quen to Callum[/quote]',
                   '> Hello\n>\n> World\n>\n> — Quen to Callum\n')
        self.check('[quote]One[br]two[/quote]', '> One\\\n> two\n')

    def test_line_break(self):
        self.check('[p]One[br]two[/p]', 'One\\\ntwo\n')

    def test_table(self):
        self.check('[table][tr][th]Stat[/th][th]Value[/th][/tr]'
                   '[tr][td]STR[/td][td][b]18[/b] [/td][/tr][tr][td]A|B[/td][/tr][/table]',
                   '| Stat | Value |\n| --- | --- |\n| STR | **18** |\n| A\\|B |  |\n')

    def test_table_line_break(self):
        self.check('[table][tr][td]One[br]two[/td][/tr][/table]',
                   '| One<br>two |\n| --- |\n')

    def test_unclosed_table(self):
        self.check('[table][tr][td]A[/td][/tr][tr]\n[h3]Next[/h3]',
                   '| A |\n| --- |\n\n### Next\n')

    def test_list(self):
        self.check('[ul][li]One[/li][li]Two[/li][/ul]', '- One\n- Two\n')
        self.check('[ol][li]One[/li][li]Two[/li][/ol]', '1. One\n2. Two\n')

    def test_nested_list(self):
        self.check('[ul][li]A[ul][li]B[/li][/ul][/li][li]C[/li][/ul]', '- A\n  - B\n- C\n')

    def test_list_of_markdown_lines(self):
        self.check('[ul]\n- One [url:x-person]X[/url]\n- Two\n[/ul]', '- One [X](x-person)\n- Two\n')

    def test_code(self):
        self.check('Use [code][b]x[/b][/code]', 'Use `[b]x[/b]`\n')
        self.check('[code]\nline 1\nline 2\n[/code]', '```\nline 1\nline 2\n```\n')

    def test_round_trip(self):
        # BBCode -> Markdown -> BBCode gives the same BBCode back (main.py
        # writes paragraphs without [p], so this BBCode doesn't use it)
        md_spec = SpecBuilder(str(ROOT / 'data' / 'md.spec')).get_spec()
        to_bbcode = BBCodeConverter(Tokenizer(md_spec))

        bbcode = ('[h2]Title[/h2]\n[b]Bold[/b], [i]italic[/i], [u]under[/u] '
                  'and a [url:https://example.com]link[/url].\n'
                  '[table]\n[tr][th]A[/th][th]B[/th][/tr]\n[tr][td]1[/td][td]2[/td][/tr]\n[/table]\n')
        self.assertEqual(to_bbcode.convert(self.converter.convert(bbcode)), bbcode)


if __name__ == '__main__':
    unittest.main()
