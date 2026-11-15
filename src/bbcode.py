"""Convert Markdown into World Anvil BBCode.

The converter works on the tokens described by data/md.spec: the token names
below must match the identifiers in that file.
"""

import re
from src.parser import Token, Tokenizer


# Block tokens (always the first token of their line)
CODE_FENCE = 'CODE_FENCE'
HEADING = 'HEADING'
TABLE_SEP = 'TABLE_SEP'
HR = 'HR'
SETEXT = 'SETEXT'
ULIST = 'ULIST'
OLIST = 'OLIST'
BLOCKQUOTE = 'BLOCKQUOTE'

# Inline tokens
ESCAPE = 'ESCAPE'
CODE_SPAN = 'CODE_SPAN'
IMAGE = 'IMAGE'
LINK = 'LINK'
ANGLE_LINK = 'ANGLE_LINK'
AUTOLINK = 'AUTOLINK'
HEADING_ID = 'HEADING_ID'
DELIM = 'DELIM'
PIPE = 'PIPE'
SPACE = 'SPACE'
CHAR = 'CHAR'

# Line breaks inside a paragraph (made by the converter, not the tokenizer)
SOFT_BREAK = 'SOFT_BREAK'
HARD_BREAK = 'HARD_BREAK'

LIST_MARKERS = {ULIST: 'ul', OLIST: 'ol'}
BLOCK_STARTS = (CODE_FENCE, HEADING, HR, ULIST, OLIST, BLOCKQUOTE)

# Emphasis delimiters and the BBCode tag each one becomes
EMPHASIS_TAGS = {'**': 'b', '__': 'u', '~~': 's', '*': 'i', '_': 'i'}

# World Anvil only has heading levels 1 to 4
MAX_HEADING_LEVEL = 4

LINK_REGEX = re.compile(r'^!?\[(?P<text>.*)\]\((?P<href>\S+?)(?:[ \t]+"[^"\n]*")?\)$')
HEADING_ID_REGEX = re.compile(r'\{#(?P<anchor>[^}]+)\}')


class BBCodeConverter:
    def __init__(self, tokenizer: Tokenizer):
        self._tokenizer = tokenizer

    def convert(self, markdown: str) -> str:
        markdown = markdown.replace('\r\n', '\n').replace('\r', '\n')

        # Group the tokens by line. A blank line is a line without tokens.
        source = markdown.split('\n')
        lines = [[] for _ in source]
        for token in self._tokenizer.tokenize(markdown):
            lines[token.line - 1].append(token)

        blocks = _Blocks(self, source, lines).parse()

        # Paragraphs are separated by a blank line; everything else by a newline
        output = ''
        was_paragraph = False
        for is_paragraph, text in blocks:
            if output:
                output += '\n\n' if is_paragraph and was_paragraph else '\n'
            output += text
            was_paragraph = is_paragraph

        return output + '\n' if output else ''

    # Inline formatting
    # -------------------------------------

    def inline(self, tokens: list) -> str:
        """Convert the tokens of a run of text (no block tokens) into BBCode."""
        tokens = list(tokens)
        parts = []
        openers = []  # (index into parts, delimiter) of emphasis that isn't closed yet

        for index, token in enumerate(tokens):
            name, value = token.name, token.value

            if name == DELIM:
                # '***' is tokenized as '**' and '*'. If the italic was opened
                # last it has to be closed first, so read it as '*' and '**'.
                following = tokens[index + 1] if index + 1 < len(tokens) else None
                if (len(value) == 2 and openers and openers[-1][1] == value[0]
                        and following is not None and following.value == value[0]
                        and following.name == DELIM):
                    tokens[index + 1] = Token(DELIM, value, following.line, following.column)
                    value = value[0]

                prev_char = tokens[index - 1].value[-1:] if index > 0 else ''
                next_char = tokens[index + 1].value[:1] if index + 1 < len(tokens) else ''

                # '**bold**' is bold, but '** not bold **' is not
                can_open = next_char != '' and not next_char.isspace()
                can_close = prev_char != '' and not prev_char.isspace()

                # Underscores inside a word are left alone, e.g. snake_case_name
                if value[0] == '_':
                    can_open = can_open and not prev_char.isalnum()
                    can_close = can_close and not next_char.isalnum()

                opener = None
                if can_close:
                    for n in range(len(openers) - 1, -1, -1):
                        if openers[n][1] == value:
                            opener = n
                            break

                if opener is not None:
                    tag = EMPHASIS_TAGS[value]
                    parts[openers[opener][0]] = f'[{tag}]'
                    parts.append(f'[/{tag}]')
                    # Anything opened in between was never closed, and stays as it is
                    del openers[opener:]
                else:
                    if can_open:
                        openers.append((len(parts), value))
                    parts.append(value)

            elif name == ESCAPE:
                parts.append(value[1:])

            elif name == CODE_SPAN:
                parts.append(f'[code]{value[1:-1]}[/code]')

            elif name in (LINK, IMAGE):
                match = LINK_REGEX.match(value)
                text = self.inline(list(self._tokenizer.tokenize(match.group('text'))))
                href = match.group('href')
                parts.append(self._link(href, text or href))

            elif name == ANGLE_LINK:
                parts.append(self._link(value[1:-1], value[1:-1]))

            elif name == AUTOLINK:
                parts.append(self._link(value, value))

            elif name == SOFT_BREAK:
                parts.append(' ')

            elif name == HARD_BREAK:
                parts.append('[br]\n')

            else:
                parts.append(value)

        return ''.join(parts)

    def inline_lines(self, lines: list) -> str:
        """Convert consecutive lines of text into BBCode, as a single line."""
        tokens = []

        for index, line in enumerate(lines):
            line = _strip(line, leading=True, trailing=False)
            is_last = index == len(lines) - 1

            # Two spaces or a backslash at the end of a line force a line break
            hard_break = False
            if line and line[-1].name == SPACE and len(line[-1].value) >= 2:
                hard_break = True
            line = _strip(line, leading=False, trailing=True)
            if not is_last and line and line[-1].name == CHAR and line[-1].value == '\\':
                hard_break = True
                line = line[:-1]

            tokens.extend(line)
            if not is_last:
                name = HARD_BREAK if hard_break else SOFT_BREAK
                tokens.append(Token(name, '\n', line[-1].line if line else 0, 0))

        return self.inline(tokens)

    @staticmethod
    def _link(href: str, text: str) -> str:
        if href.startswith('www.'):
            href = 'https://' + href

        return f'[url:{href}]{text}[/url]'


class _Blocks:
    """Splits the lines of a document into blocks, and converts each of them."""

    def __init__(self, converter: BBCodeConverter, source: list, lines: list):
        self._converter = converter
        self._source = source   # Text of every line
        self._lines = lines     # Tokens of every line
        self._pos = 0
        self._blocks = []       # (is_paragraph, bbcode)

    def parse(self) -> list:
        while self._pos < len(self._lines):
            if self._is_blank(self._pos):
                self._pos += 1
                continue

            first = self._first(self._pos)
            if first == CODE_FENCE:
                self._code_block()
            elif self._is_table_start(self._pos):
                self._table()
            elif first == HEADING:
                self._add(self._heading([self._lines[self._pos][1:]], self._heading_level()))
                self._pos += 1
            elif first == HR:
                self._add('[hr]')
                self._pos += 1
            elif first in LIST_MARKERS:
                self._list()
            elif first == BLOCKQUOTE:
                self._blockquote()
            else:
                self._paragraph()

        return self._blocks

    # Helpers
    # -------------------------------------

    def _add(self, bbcode: str, is_paragraph: bool = False) -> None:
        self._blocks.append((is_paragraph, bbcode))

    def _first(self, pos: int) -> str:
        line = self._lines[pos]
        return line[0].name if line else None

    def _is_blank(self, pos: int) -> bool:
        return all(token.name == SPACE for token in self._lines[pos])

    def _is_table_start(self, pos: int) -> bool:
        if pos + 1 >= len(self._lines):
            return False

        has_pipe = any(token.name == PIPE for token in self._lines[pos])
        return has_pipe and self._first(pos + 1) == TABLE_SEP

    def _starts_block(self, pos: int) -> bool:
        return self._first(pos) in BLOCK_STARTS or self._is_table_start(pos)

    # Blocks
    # -------------------------------------

    def _heading_level(self) -> int:
        return len(self._lines[self._pos][0].value.strip())

    def _heading(self, lines: list, level: int) -> str:
        tag = f'h{min(level, MAX_HEADING_LEVEL)}'

        # '# Title {#my-anchor}' becomes '[h1|my-anchor]Title[/h1]'
        anchor = ''
        if lines[-1] and lines[-1][-1].name == HEADING_ID:
            anchor = '|' + HEADING_ID_REGEX.search(lines[-1][-1].value).group('anchor')
            lines = lines[:-1] + [lines[-1][:-1]]

        return f'[{tag}{anchor}]{self._converter.inline_lines(lines)}[/{tag}]'

    def _code_block(self) -> None:
        self._pos += 1
        start = self._pos
        while self._pos < len(self._lines) and self._first(self._pos) != CODE_FENCE:
            self._pos += 1

        code = '\n'.join(self._source[start:self._pos])
        self._add(f'[code]\n{code}\n[/code]')
        self._pos += 1  # Closing fence

    def _paragraph(self) -> None:
        lines = [self._lines[self._pos]]
        self._pos += 1

        while self._pos < len(self._lines) and not self._is_blank(self._pos):
            line = self._lines[self._pos]

            # Text with a line of ='s or -'s under it is a heading
            if line[0].name == SETEXT or (line[0].name == HR and '-' in line[0].value):
                level = 1 if line[0].name == SETEXT else 2
                self._add(self._heading(lines, level))
                self._pos += 1
                return

            if self._starts_block(self._pos):
                break

            lines.append(line)
            self._pos += 1

        self._add(self._converter.inline_lines(lines), is_paragraph=True)

    def _blockquote(self) -> None:
        quoted = []
        while self._pos < len(self._lines) and self._first(self._pos) == BLOCKQUOTE:
            marker = self._lines[self._pos][0].value
            quoted.append(self._source[self._pos][len(marker):])
            self._pos += 1

        # The quoted text is Markdown itself
        inner = self._converter.convert('\n'.join(quoted)).rstrip('\n')
        self._add(f'[quote]{inner}[/quote]')

    def _table(self) -> None:
        rows = [f'[tr]{self._cells("th")}[/tr]']
        self._pos += 2  # Header row and separator row

        while (self._pos < len(self._lines) and not self._is_blank(self._pos)
               and any(token.name == PIPE for token in self._lines[self._pos])):
            rows.append(f'[tr]{self._cells("td")}[/tr]')
            self._pos += 1

        self._add('[table]\n' + '\n'.join(rows) + '\n[/table]')

    def _cells(self, tag: str) -> str:
        cells = [[]]
        for token in self._lines[self._pos]:
            if token.name == PIPE:
                cells.append([])
            else:
                cells[-1].append(token)

        # The pipes at the start and end of a row are optional
        cells = [_strip(cell) for cell in cells]
        if not cells[0]:
            cells = cells[1:]
        if cells and not cells[-1]:
            cells = cells[:-1]

        return ''.join(f'[{tag}]{self._converter.inline(cell)}[/{tag}]' for cell in cells)

    def _list(self) -> None:
        items = []  # (indentation, 'ul' or 'ol', lines of text)

        while self._pos < len(self._lines):
            # Blank lines are allowed between the items of a list
            if self._is_blank(self._pos):
                after = self._pos
                while after < len(self._lines) and self._is_blank(after):
                    after += 1
                if after < len(self._lines) and self._first(after) in LIST_MARKERS:
                    self._pos = after
                    continue
                break

            line = self._lines[self._pos]
            if line[0].name in LIST_MARKERS:
                marker = line[0].value.expandtabs(4)
                indent = len(marker) - len(marker.lstrip())
                items.append((indent, LIST_MARKERS[line[0].name], [line[1:]]))
            elif self._starts_block(self._pos):
                break
            else:
                # A line of text right under an item is part of that item
                items[-1][2].append(line)

            self._pos += 1

        self._add(self._nest(items))

    def _nest(self, items: list) -> str:
        output = []
        levels = []  # (indentation, 'ul' or 'ol') of every list that is still open

        def close_level():
            output.append(f'[/li]\n[/{levels.pop()[1]}]')

        for indent, kind, lines in items:
            if not levels or indent >= levels[-1][0] + 2:
                # First item, or an item indented (by at least two spaces)
                # further than the list it follows: start a list (inside of
                # the previous item, if any)
                levels.append((indent, kind))
                output.append(f'[{kind}]\n')
            else:
                # Indented less than the item before it: go back up a level,
                # and then further up for as long as the item isn't indented
                # further than the list above
                if indent < levels[-1][0] and len(levels) > 1:
                    close_level()
                    while len(levels) > 1 and indent <= levels[-2][0]:
                        close_level()

                output.append('[/li]\n')

                # Going from bullets to numbers (or back) starts a new list
                if kind != levels[-1][1]:
                    old_kind = levels.pop()[1]
                    output.append(f'[/{old_kind}]\n[{kind}]\n')
                    levels.append((indent, kind))

            output.append('[li]' + self._converter.inline_lines(lines))

        while levels:
            close_level()

        return ''.join(output)


def _strip(tokens: list, leading: bool = True, trailing: bool = True) -> list:
    """Remove the whitespace tokens at the start and/or end of a list of tokens."""
    start, end = 0, len(tokens)

    if leading:
        while start < end and tokens[start].name == SPACE:
            start += 1
    if trailing:
        while end > start and tokens[end - 1].name == SPACE:
            end -= 1

    return tokens[start:end]
