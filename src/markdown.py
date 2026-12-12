"""Convert World Anvil BBCode into Markdown: the opposite of src/bbcode.py.

The converter works on the tokens described by data/bbcode.spec. It builds a
tree of the known tags, then writes each of them as Markdown. Text outside of
tags is kept exactly as it is, because World Anvil articles often already
contain Markdown (lists, links, headings), and tags it doesn't know (such as
[articletoc]) are kept as text too.

Where a choice was needed, the Markdown is what src/bbcode.py turns back into
the same BBCode: [u] becomes __underline__, and [br] a backslash line break.
"""

import re
from src.parser import Tokenizer


# Token names from data/bbcode.spec
OPEN_TAG = 'OPEN_TAG'
CLOSE_TAG = 'CLOSE_TAG'

TAG_REGEX = re.compile(r'^\[/?(?P<name>[A-Za-z][A-Za-z0-9]*)(?:[:=|](?P<arg>[^\]]*))?\]$')

# Emphasis tags and the Markdown delimiter each one becomes
EMPHASIS = {'b': '**', 'i': '*', 'u': '__', 's': '~~'}

# [h|anchor] is the article title World Anvil puts at the top of an article
HEADINGS = {'h': 1, 'h1': 1, 'h2': 2, 'h3': 3, 'h4': 4, 'h5': 5, 'h6': 6}

# Block tags close any of these that are still open, e.g. a table missing [/table]
CLOSED_BY_BLOCK = {'p', 'table', 'tr', *HEADINGS}
BLOCKS = {'p', 'quote', 'table', 'ul', 'ol', 'hr', *HEADINGS}
CELLS = {'td', 'th'}
VOID = {'br', 'hr'}
KNOWN = {*EMPHASIS, *BLOCKS, *CELLS, 'tr', 'li', 'url', 'br', 'code'}

# A [br], until it's known whether it's a line break or a paragraph break
BR = '\x00'
BREAKS_REGEX = re.compile(r'[ \t]*\x00(?:[ \t\n]*\x00)*[ \t]*\n?')

# World Anvil makes an anchor like this for every heading; they aren't worth keeping
UUID_REGEX = re.compile(r'^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$', re.I)
ANCHOR_REGEX = re.compile(r'^[A-Za-z][\w-]*$')


class _Node:
    def __init__(self, name: str, arg: str = None):
        self.name = name
        self.arg = arg
        self.children = []  # Text (str) and _Nodes


class MarkdownConverter:
    def __init__(self, tokenizer: Tokenizer):
        self._tokenizer = tokenizer
        self.unknown_tags = set()  # Tags kept as text by the last convert()

    def convert(self, bbcode: str) -> str:
        bbcode = bbcode.replace('\r\n', '\n').replace('\r', '\n')
        self.unknown_tags = set()

        blocks = self._blocks(self._parse(bbcode).children)
        return '\n\n'.join(blocks) + '\n' if blocks else ''

    # Parsing
    # -------------------------------------

    def _parse(self, bbcode: str) -> _Node:
        root = _Node('root')
        stack = [root]
        line = 1

        tokens = list(self._tokenizer.tokenize(bbcode))
        for index, token in enumerate(tokens):
            # The tokenizer leaves out line breaks: put them back
            if token.line > line:
                _add_text(stack[-1], '\n' * (token.line - line))
                line = token.line

            match = TAG_REGEX.match(token.value) if token.name in (OPEN_TAG, CLOSE_TAG) else None
            name = match.group('name').lower() if match else None

            # Everything inside [code] is text, up to [/code]
            if stack[-1].name == 'code' and not (token.name == CLOSE_TAG and name == 'code'):
                name = None

            if name in KNOWN:
                if token.name == OPEN_TAG:
                    _open(stack, name, match.group('arg'))
                else:
                    _close(stack, name)
            else:
                # '[Test](Test-person)' is a Markdown link, not a tag
                following = tokens[index + 1] if index + 1 < len(tokens) else None
                is_link = (following is not None and following.line == token.line
                           and following.value.startswith('('))
                if name is not None and not is_link:
                    self.unknown_tags.add(f'[{name}]')
                _add_text(stack[-1], token.value)

        return root

    # Blocks
    # -------------------------------------

    def _blocks(self, nodes: list) -> list:
        """Convert nodes into a list of Markdown blocks."""
        blocks = []
        run = []  # Text and inline tags between blocks

        def flush():
            text = _breaks(self._inline(run).strip('\n' + BR).rstrip())
            if text.strip():
                blocks.append(text)
            run.clear()

        for node in nodes:
            is_code_block = (isinstance(node, _Node) and node.name == 'code'
                             and '\n' in _text(node).strip('\n'))
            if isinstance(node, _Node) and (node.name in BLOCKS or is_code_block):
                flush()
                block = self._block(node)
                if block:
                    blocks.append(block)
            else:
                run.append(node)

        flush()
        return blocks

    def _block(self, node: _Node) -> str:
        name = node.name

        if name == 'p':
            text = self._inline(node.children).replace('\n', BR)
            return _breaks(text.strip(' \t\n' + BR))

        if name in HEADINGS:
            text = self._inline(node.children).replace('\n', ' ').replace(BR, ' ').strip()
            if not text:
                return ''
            anchor = (node.arg or '').strip()
            if anchor and ANCHOR_REGEX.match(anchor) and not UUID_REGEX.match(anchor):
                text += f' {{#{anchor}}}'
            return '#' * HEADINGS[name] + ' ' + text

        if name == 'hr':
            return '---'

        if name == 'code':
            return '```\n' + _text(node).strip('\n') + '\n```'

        if name == 'quote':
            return self._quote(node)

        if name == 'table':
            return self._table(node)

        return self._list(node)

    def _quote(self, node: _Node) -> str:
        # [quote]Text|Who said it[/quote]: the last '|' starts the attribution
        body, author = node.children, []
        for index in range(len(body) - 1, -1, -1):
            child = body[index]
            if isinstance(child, str) and '|' in child:
                before, after = child.rsplit('|', 1)
                body, author = body[:index] + [before], [after] + body[index + 1:]
                break

        lines = '\n\n'.join(self._blocks(body)).split('\n')
        author = self._inline(author).replace('\n', ' ').replace(BR, ' ').strip()
        if author:
            lines += ['', f'— {author}']

        return '\n'.join(f'> {line}' if line else '>' for line in lines)

    def _table(self, node: _Node) -> str:
        rows = []
        for row in _children(node, 'tr'):
            cells = [self._cell(cell) for cell in row.children
                     if isinstance(cell, _Node) and cell.name in CELLS]
            if cells:
                rows.append(cells)

        if not rows:
            return ''

        # Markdown tables need a header row, and every row as many cells as it
        columns = max(len(row) for row in rows)
        rows = [row + [''] * (columns - len(row)) for row in rows]
        rows.insert(1, ['---'] * columns)

        return '\n'.join('| ' + ' | '.join(row) + ' |' for row in rows)

    def _cell(self, node: _Node) -> str:
        # A table row has to fit on one line
        text = self._inline(node.children).replace('\n', ' ').strip(' \t' + BR)
        text = BREAKS_REGEX.sub(lambda match: '<br>' * match.group().count(BR), text)
        return text.replace('|', '\\|')

    def _list(self, node: _Node) -> str:
        items = _children(node, 'li')

        # [ul] around lines that are already a Markdown list ("- item")
        if not items:
            return _breaks(self._inline(node.children).strip('\n' + BR).rstrip())

        lines = []
        for number, item in enumerate(items, start=1):
            marker = f'{number}. ' if node.name == 'ol' else '- '
            text = '\n'.join(self._blocks(item.children)) or ''
            for index, line in enumerate(text.split('\n')):
                if index == 0:
                    lines.append(marker + line)
                else:
                    # Nested lists and continued text line up under the item
                    lines.append(' ' * len(marker) + line if line else '')

        return '\n'.join(lines)

    # Inline formatting
    # -------------------------------------

    def _inline(self, nodes: list) -> str:
        parts = []

        for node in nodes:
            if isinstance(node, str):
                parts.append(node)
            elif node.name in EMPHASIS:
                parts.append(_emphasis(EMPHASIS[node.name], self._inline(node.children)))
            elif node.name == 'url':
                parts.append(self._link(node))
            elif node.name in VOID:
                parts.append(BR)
            elif node.name == 'code':
                parts.append(_code_span(_text(node)))
            elif node.name in BLOCKS or node.name in ('li', 'tr'):
                # A block where only inline text fits, e.g. a [p] in a table cell
                parts.append(self._inline(node.children) + BR)
            else:
                parts.append(self._inline(node.children))

        return ''.join(parts)

    def _link(self, node: _Node) -> str:
        text = self._inline(node.children).strip()
        href = (node.arg or '').strip() or text  # [url]address[/url]

        if not href:
            return text
        if text == href and re.match(r'^https?://\S+$', href):
            return f'<{href}>'

        # Addresses with spaces, such as World Anvil's [url:Some Name-person], need <>
        if re.search(r'[\s()<>]', href):
            href = f'<{href}>'

        return f'[{text or href}]({href})'


# Helpers
# -------------------------------------

def _open(stack: list, name: str, arg: str) -> None:
    if name in BLOCKS:
        while stack[-1].name in CLOSED_BY_BLOCK:
            stack.pop()
    elif name == 'tr':
        while stack[-1].name in ('tr', *CELLS):
            stack.pop()
    elif name in CELLS:
        while stack[-1].name in CELLS:
            stack.pop()
    elif name == 'li':
        while stack[-1].name == 'li':
            stack.pop()

    node = _Node(name, arg)
    stack[-1].children.append(node)
    if name not in VOID:
        stack.append(node)


def _close(stack: list, name: str) -> None:
    # Close the tag, and anything opened inside of it that wasn't closed.
    # A closing tag that wasn't opened is left out.
    for index in range(len(stack) - 1, 0, -1):
        if stack[index].name == name:
            del stack[index:]
            return


def _add_text(node: _Node, text: str) -> None:
    if node.children and isinstance(node.children[-1], str):
        node.children[-1] += text
    else:
        node.children.append(text)


def _children(node: _Node, name: str) -> list:
    return [child for child in node.children if isinstance(child, _Node) and child.name == name]


def _text(node: _Node) -> str:
    return ''.join(child if isinstance(child, str) else _text(child) for child in node.children)


def _breaks(text: str) -> str:
    """Turn [br]s into line breaks, or a paragraph break where there are two or more."""
    def replace(match):
        return '\n\n' if match.group().count(BR) >= 2 else '\\\n'

    return BREAKS_REGEX.sub(replace, text)


def _emphasis(delimiter: str, text: str) -> str:
    # '[i]his [/i]story' must become '*his* story': Markdown emphasis can't
    # start or end with a space
    match = re.match(r'^([\s\x00]*)(.*?)([\s\x00]*)$', text, re.S)
    lead, body, trail = match.groups()
    if not body:
        return text

    return f'{lead}{delimiter}{body}{delimiter}{trail}'


def _code_span(code: str) -> str:
    fence = '``' if '`' in code else '`'
    return f'{fence}{code}{fence}'
