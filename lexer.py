KEYWORDS = {
    "int", "float", "char", "bool", "const",
    "if", "else", "for", "while", "return", "true", "false",
}

TYPE_KEYWORDS = {"int", "float", "char", "bool"}

TWO_CHAR_OPERATORS = {"==", "!=", "<=", ">=", "&&", "||", "++", "--"}
ONE_CHAR_OPERATORS = {"+", "-", "*", "/", "%", "=", "<", ">", "!"}
DELIMITERS = {"(", ")", "{", "}", ";", ","}

ESCAPES = {"n": "\n", "t": "\t", "0": "\0", "\\": "\\", "'": "'", '"': '"'}


# one token produced by the scanner, remembers where it came from
class Token:
    def __init__(self, kind, value, line, col):
        self.kind = kind
        self.value = value
        self.line = line
        self.col = col

    def __repr__(self):
        return f"Token({self.kind}, {self.value!r}, line {self.line})"


# walks over the source text character by character and groups them into tokens
class Lexer:
    def __init__(self, source):
        self.src = source
        self.pos = 0
        self.line = 1
        self.col = 1
        self.tokens = []
        self.errors = []

    # look at a character without moving forward
    def peek(self, ahead=0):
        i = self.pos + ahead
        return self.src[i] if i < len(self.src) else ""

    # move one character forward and keep line/column counters right
    def advance(self):
        ch = self.src[self.pos]
        self.pos += 1
        if ch == "\n":
            self.line += 1
            self.col = 1
        else:
            self.col += 1
        return ch

    def add(self, kind, value, line, col):
        self.tokens.append(Token(kind, value, line, col))

    def error(self, msg, line):
        self.errors.append(f"Lexical error at line {line}: {msg}")

    # main loop, returns the token list (errors are collected on the side)
    def tokenize(self):
        while self.pos < len(self.src):
            ch = self.peek()
            line, col = self.line, self.col

            if ch in " \t\r\n":
                self.advance()
            elif ch == "/" and self.peek(1) == "/":
                while self.pos < len(self.src) and self.peek() != "\n":
                    self.advance()
            elif ch == "/" and self.peek(1) == "*":
                self.skip_block_comment(line)
            elif ch.isalpha() or ch == "_":
                self.read_word(line, col)
            elif ch.isdigit() or (ch == "." and self.peek(1).isdigit()):
                self.read_number(line, col)
            elif ch == "'":
                self.read_char(line, col)
            elif ch == '"':
                self.read_bad_string(line)
            elif ch + self.peek(1) in TWO_CHAR_OPERATORS:
                self.advance()
                self.advance()
                self.add("OPERATOR", ch + self.src[self.pos - 1], line, col)
            elif ch in ONE_CHAR_OPERATORS:
                self.advance()
                self.add("OPERATOR", ch, line, col)
            elif ch in DELIMITERS:
                self.advance()
                self.add("DELIMITER", ch, line, col)
            elif ch in "&|":
                self.advance()
                self.error(f"invalid operator '{ch}' (did you mean '{ch}{ch}'?)", line)
            else:
                self.advance()
                self.error(f"invalid character '{ch}'", line)

        self.add("EOF", "<end of file>", self.line, self.col)
        return self.tokens

    # skips /* ... */ and complains if the file ends before the comment closes
    def skip_block_comment(self, start_line):
        self.advance()
        self.advance()
        while self.pos < len(self.src):
            if self.peek() == "*" and self.peek(1) == "/":
                self.advance()
                self.advance()
                return
            self.advance()
        self.error("comment opened here is never closed", start_line)

    # reads identifiers and keywords, also catches things like 'my$var'
    def read_word(self, line, col):
        start = self.pos
        while self.peek().isalnum() or self.peek() == "_":
            self.advance()
        word = self.src[start:self.pos]
        if self.peek() and self.peek() in "$@#?`~":
            while self.peek() and (self.peek().isalnum() or self.peek() in "_$@#?`~"):
                self.advance()
            bad = self.src[start:self.pos]
            self.error(f"invalid identifier '{bad}'", line)
            return
        if word in KEYWORDS:
            self.add("KEYWORD", word, line, col)
        else:
            self.add("IDENTIFIER", word, line, col)

    # reads int and float literals and rejects shapes like 12abc, 1.2.3 or 5.
    def read_number(self, line, col):
        start = self.pos
        while self.peek().isdigit():
            self.advance()
        is_float = False
        if self.peek() == ".":
            is_float = True
            self.advance()
            while self.peek().isdigit():
                self.advance()
        bad = False
        while self.peek() and (self.peek().isalnum() or self.peek() in "._"):
            bad = True
            self.advance()
        text = self.src[start:self.pos]
        if bad:
            self.error(f"malformed number '{text}'", line)
        elif text.endswith(".") or text.startswith("."):
            self.error(f"malformed float '{text}' (digits needed on both sides of '.')", line)
        elif is_float:
            self.add("FLOAT_LITERAL", text, line, col)
        else:
            self.add("INT_LITERAL", text, line, col)

    # reads a character literal like 'a' or '\n'
    def read_char(self, line, col):
        self.advance()
        chars = []
        while self.pos < len(self.src) and self.peek() not in "'\n":
            ch = self.advance()
            if ch == "\\" and self.pos < len(self.src) and self.peek() != "\n":
                esc = self.advance()
                if esc not in ESCAPES:
                    self.error(f"unknown escape sequence '\\{esc}'", line)
                    chars.append(esc)
                else:
                    chars.append("\\" + esc)
            else:
                chars.append(ch)
        if self.peek() != "'":
            self.error("character literal is not closed", line)
            return
        self.advance()
        if len(chars) == 0:
            self.error("empty character literal ''", line)
        elif len(chars) > 1:
            self.error(f"character literal '{''.join(chars)}' has more than one character", line)
        else:
            self.add("CHAR_LITERAL", "'" + chars[0] + "'", line, col)

    # SmartLang has no strings, so anything in double quotes is reported and skipped
    def read_bad_string(self, line):
        self.advance()
        while self.pos < len(self.src) and self.peek() not in '"\n':
            self.advance()
        if self.peek() == '"':
            self.advance()
        self.error("string literals are not supported in SmartLang", line)


# small helper so other files can just call tokenize(source)
def tokenize(source):
    lexer = Lexer(source)
    tokens = lexer.tokenize()
    return tokens, lexer.errors


# prints tokens as a neat table
def format_tokens(tokens):
    lines = [f"{'No.':<5}{'Line':<6}{'Type':<16}Lexeme", "-" * 45]
    for i, tok in enumerate(tokens, 1):
        if tok.kind == "EOF":
            continue
        lines.append(f"{i:<5}{tok.line:<6}{tok.kind:<16}{tok.value}")
    return "\n".join(lines)
