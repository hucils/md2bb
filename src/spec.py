import re


SECTION_TERM = '%'
COMMENT_PREFIX = '#'


class SpecError(Exception):
    """Raised when a language specification file can't be parsed."""


def remove_comment(text: str, inline: bool = True) -> str:
    """Strip a comment from an (already stripped) line of a spec file.

    Regex lines must pass inline=False: only a line that *starts* with the
    comment prefix is a comment there, so that regexes can contain '#'.
    """
    if not inline:
        return '' if text.startswith(COMMENT_PREFIX) else text

    start = text.find(COMMENT_PREFIX)

    return text if start == -1 else text[:start].strip()


def next_line(file_iter) -> str:
    try:
        return next(file_iter)
    except StopIteration:
        return None


class Spec:
    MISMATCH = 'MISMATCH'
    NEWLINE = 'NEWLINE'

    def __init__(self):
        self._keywords = set()
        self._tokens = []

    def __str__(self) -> str:
        s = 'Keywords:\n'
        for kw in self._keywords:
            s += f'\t{kw}\n'

        s += 'Tokens:\n'
        for t_id, t_re in self._tokens:
            s += f'\t{t_id:20} /{t_re}/\n'

        return s

    def add_keyword(self, keyword: str) -> None:
        self._keywords.add(keyword)

    def add_token(self, identifier: str, regex: str) -> None:
        token = identifier, regex
        self._tokens.append(token)

    def has_token(self, identifier: str) -> bool:
        return any(t_id == identifier for t_id, _ in self._tokens)

    def is_keyword(self, text: str) -> bool:
        return text in self._keywords

    def get_tokens(self) -> tuple:
        for token in self._tokens:
            yield token


class SpecBuilder:
    def __init__(self, filename: str):
        self._spec = Spec()
        self._data = {
            "filename": filename
        }

        self._state = _OpenFile(self)
        self.run()

    def run(self) -> None:
        while self._state is not None:
            self._state = self._state.run()

        error = self._data.get('error')
        if error is not None:
            raise SpecError(f"{self._data['filename']}: {error}")

    def set_data(self, key, value) -> None:
        self._data[key] = value

    def get_data(self, key):
        return self._data[key]

    def get_spec(self) -> Spec:
        return self._spec


class _BuilderState:
    def __init__(self, context: SpecBuilder):
        self._context = context
        self._spec = self._context.get_spec()

    def _set_data(self, key, value):
        self._context.set_data(key, value)

    def _get_data(self, key):
        return self._context.get_data(key)

    def _update_data(self, key, update_func):
        data = self._get_data(key)
        update_func(data)
        self._set_data(key, data)

    def run(self) -> '_BuilderState':
        raise NotImplementedError


class _OpenFile(_BuilderState):
    def run(self) -> _BuilderState:
        filename = self._get_data('filename')
        fin = open(filename, 'r')
        self._set_data('fin', fin)
        self._set_data('lines', iter(fin))

        return _ParseKeywords(self._context)


class _ParseKeywords(_BuilderState):
    REGEX = re.compile(r'^[a-zA-Z]+[a-zA-Z0-9_]*$')

    def __init__(self, context: SpecBuilder):
        super().__init__(context)

        self.fin = self._get_data('lines')

    def run(self) -> _BuilderState:
        line = next_line(self.fin)

        # If the file ends before the keyword section does, then error
        if line is None:
            return _Error(self._context,
                f"Missing '{SECTION_TERM}' line between the keyword and token sections")

        line = line.strip()
        line = remove_comment(line)

        # If empty line, ignore and continue
        if line == '':
            return self

        # If end of section, continue to next state
        if line.startswith(SECTION_TERM):
            return _ParseTokens(self._context)

        # If line is not valid (doesn't match regex), then error
        if self.REGEX.match(line) is None:
            return _Error(self._context, f"Invalid keyword '{line}'")

        # Otherwise, parse line
        self._spec.add_keyword(line)

        return self


class _ParseTokens(_BuilderState):
    REGEX = re.compile(r'^[a-zA-Z]+[a-zA-Z0-9_]*$')

    def __init__(self, context: SpecBuilder):
        super().__init__(context)

        self.fin = self._get_data('fin')
        self._set_data('tokens', [])

    def _next_line(self, inline_comments: bool = True) -> str:
        line = ''

        while len(line) == 0:
            line = next_line(self.fin)

            if line is None:
                return None

            line = line.strip()
            line = remove_comment(line, inline=inline_comments)

        return line

    def run(self) -> _BuilderState:
        # Get token identifier
        token_id = self._next_line()

        # If end of section, continue to next state
        if token_id is None or token_id.startswith(SECTION_TERM):
            return _AddDefaultTokens(self._context)

        # If token identifier is not valid (doesn't match regex), then error
        if self.REGEX.match(token_id) is None:
            return _Error(self._context, f"Invalid token identifier '{token_id}'")

        if self._spec.has_token(token_id) or token_id in (Spec.MISMATCH, Spec.NEWLINE):
            return _Error(self._context, f"Duplicate token identifier '{token_id}'")

        # -------------------

        # Get token regex specification. A '#' only starts a comment here if
        # it is the first character of the line, so regexes can contain it.
        token_regex = self._next_line(inline_comments=False)

        # If end of file or section, error
        if token_regex is None or token_regex.startswith(SECTION_TERM):
            return _Error(self._context, f"No regex specification found for identifier '{token_id}'")

        try:
            re.compile(token_regex)
        except re.error as err:
            return _Error(self._context, f"Invalid regex for identifier '{token_id}': {err}")

        self._spec.add_token(token_id, token_regex)

        return self


class _AddDefaultTokens(_BuilderState):
    def run(self) -> _BuilderState:
        self._spec.add_token(Spec.MISMATCH, r'.')
        self._spec.add_token(Spec.NEWLINE, r'\n')

        return _Cleanup(self._context)


class _Error(_BuilderState):
    def __init__(self, context: SpecBuilder, reason: str = None):
        super().__init__(context)

        self._reason = reason if reason is not None else 'Unspecified error'

    def run(self) -> _BuilderState:
        # SpecBuilder.run() raises this as a SpecError once cleanup is done
        self._set_data('error', self._reason)

        return _Cleanup(self._context)


class _Cleanup(_BuilderState):
    def run(self) -> _BuilderState:
        fin = self._get_data('fin')
        fin.close()

        return None
