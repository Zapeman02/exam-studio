"""Reads `const NAME = <literal>;` statements from the inline scripts of a generated mock or flashcard page.

Only JS literals are supported (objects, arrays, strings, numbers, true/false/null, and names of earlier consts),
which is all the skills' pages use. Nothing is executed.
"""
import re

NUMBER = re.compile(r"-?\d+(\.\d+)?([eE][+-]?\d+)?")
NAME = re.compile(r"[A-Za-z_$][\w$]*")
DECLARE = re.compile(r"(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*=")
SCRIPT = re.compile(r"<script(?![^>]*\bsrc=)[^>]*>(.*?)</script>", re.S | re.I)
ESCAPES = {"n": "\n", "t": "\t", "r": "\r", "b": "\b", "f": "\f", "v": "\v", "0": "\0"}


class Parser:
    def __init__(self, text, env):
        self.s = text
        self.i = 0
        self.env = env

    def error(self, what):
        return ValueError(f"{what} at offset {self.i}")

    def skip(self):
        while self.i < len(self.s):
            if self.s[self.i].isspace():
                self.i += 1
            elif self.s.startswith("//", self.i):
                end = self.s.find("\n", self.i)
                self.i = len(self.s) if end < 0 else end + 1
            elif self.s.startswith("/*", self.i):
                end = self.s.find("*/", self.i)
                self.i = len(self.s) if end < 0 else end + 2
            else:
                break

    def peek(self):
        self.skip()
        return self.s[self.i] if self.i < len(self.s) else ""

    def expect(self, char):
        if self.peek() != char:
            raise self.error(f"expected {char!r}")
        self.i += 1

    def value(self):
        c = self.peek()
        if c == "{":
            return self.obj()
        if c == "[":
            return self.array()
        if c in "'\"`":
            return self.string()
        number = NUMBER.match(self.s, self.i)
        if number:
            self.i = number.end()
            text = number.group()
            return float(text) if any(ch in text for ch in ".eE") else int(text)
        name = NAME.match(self.s, self.i)
        if name:
            self.i = name.end()
            word = name.group()
            if word in ("true", "false", "null"):
                return {"true": True, "false": False, "null": None}[word]
            if word in self.env:
                return self.env[word]
            raise self.error(f"unknown name {word}")
        raise self.error("unexpected character")

    def string(self):
        quote = self.s[self.i]
        self.i += 1
        out = []
        while self.i < len(self.s):
            c = self.s[self.i]
            if c == quote:
                self.i += 1
                return "".join(out)
            if c == "\\":
                nxt = self.s[self.i + 1]
                if nxt == "u":
                    out.append(chr(int(self.s[self.i + 2:self.i + 6], 16)))
                    self.i += 6
                    continue
                if nxt == "\n":
                    self.i += 2
                    continue
                out.append(ESCAPES.get(nxt, nxt))
                self.i += 2
                continue
            if quote == "`" and self.s.startswith("${", self.i):
                raise self.error("template expressions are not supported")
            out.append(c)
            self.i += 1
        raise self.error("unterminated string")

    def array(self):
        self.expect("[")
        items = []
        while self.peek() != "]":
            items.append(self.value())
            if self.peek() == ",":
                self.i += 1
            elif self.peek() != "]":
                raise self.error("expected ',' or ']'")
        self.i += 1
        return items

    def obj(self):
        self.expect("{")
        out = {}
        while self.peek() != "}":
            c = self.peek()
            if c in "'\"":
                key = self.string()
            else:
                match = NAME.match(self.s, self.i) or NUMBER.match(self.s, self.i)
                if not match:
                    raise self.error("expected a key")
                key = match.group()
                self.i = match.end()
            self.expect(":")
            out[key] = self.value()
            if self.peek() == ",":
                self.i += 1
            elif self.peek() != "}":
                raise self.error("expected ',' or '}'")
        self.i += 1
        return out


def consts(script):
    """All top-level `const X = literal;` values in a script, in order. Stops at the first statement it can't read."""
    env = {}
    p = Parser(script, env)
    while True:
        p.skip()
        match = DECLARE.match(p.s, p.i)
        if not match:
            return env
        p.i = match.end()
        env[match.group(1)] = p.value()
        if p.peek() == ";":
            p.i += 1


def page_consts(html):
    env = {}
    for script in SCRIPT.findall(html):
        env.update(consts(script))
    return env
