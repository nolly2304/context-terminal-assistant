"""Remove secrets from a command line before it is stored or sent anywhere (N4).

The rules are deliberately conservative: it is better to hide a harmless value than to
store a password. Every match is replaced by ``<redacted>``, keeping the surrounding
command so that it is still useful for prediction (``mysql -u root -p<redacted>``).
"""

from __future__ import annotations

import re

MASK = "<redacted>"

# A value on the command line: quoted, or a run of non-space characters.
_VALUE = r"""(?:'[^']*'|"[^"]*"|[^\s'"]+)"""

# Words that mark a secret when they appear in an option or variable name.
_SECRET_WORD = (
    r"(?:password|passwd|passphrase|pass(?![a-z])|pwd(?![a-z])|secret|token|"
    r"api[-_]?key|apikey|access[-_]?key|private[-_]?key|auth(?!or)|credentials?)"
)

_RULES: list[tuple[re.Pattern[str], str]] = [
    # Credentials inside URLs: https://user:secret@host -> https://user:<redacted>@host
    (re.compile(r"(\b[a-zA-Z][a-zA-Z0-9+.-]*://[^\s:/@]+:)[^\s@/]+(@)"), rf"\1{MASK}\2"),
    # Long options with a secret-sounding name: --password=x, --api-key x, --token 'x'
    (re.compile(rf"(--?[\w-]*{_SECRET_WORD}[\w-]*(?<!-stdin)(?:=|\s+))(?!-){_VALUE}", re.I),
     rf"\1{MASK}"),
    # Environment-style assignments: GITHUB_TOKEN=x, export DB_PASSWORD="x"
    (re.compile(rf"(\b\w*{_SECRET_WORD}\w*=){_VALUE}", re.I), rf"\1{MASK}"),
    # HTTP authorisation headers: -H 'Authorization: Bearer x'
    (re.compile(r"(Authorization:\s*)(?:(?:Bearer|Basic|Token)\s+)?[^\s'\"]+", re.I),
     rf"\1{MASK}"),
    # mysql/mariadb take the password glued to -p: mysql -u root -phunter2
    (re.compile(r"(\b(?:mysql|mysqldump|mariadb|mysqladmin)\b[^|;&]*?\s-p)(?!\s)\S+"),
     rf"\1{MASK}"),
    # nmcli takes Wi-Fi passwords as a bare word: nmcli dev wifi connect Home password x
    (re.compile(rf"(\bnmcli\b[^|;&]*?\s(?:password|[\w.-]*psk)\s+){_VALUE}"), rf"\1{MASK}"),
    # Configuration commands: aws configure set aws_secret_access_key x, npm config set _authToken x
    (re.compile(rf"(\b(?:set|config)\s+[\w.:-]*{_SECRET_WORD}[\w.:-]*\s+){_VALUE}", re.I),
     rf"\1{MASK}"),
    # sshpass -p secret
    (re.compile(rf"(\bsshpass\s+-p\s*){_VALUE}"), rf"\1{MASK}"),
    # curl -u user:password
    (re.compile(rf"(\bcurl\b[^|;&]*?\s(?:-u|--user)\s+[^:\s]+:){_VALUE}"), rf"\1{MASK}"),
]

# Well-known token formats, wherever they appear.
_TOKENS = re.compile(
    r"\b(?:"
    r"gh[pousr]_[A-Za-z0-9]{36,}"           # GitHub
    r"|github_pat_[A-Za-z0-9_]{40,}"         # GitHub fine-grained
    r"|AKIA[0-9A-Z]{16}"                     # AWS access key id
    r"|xox[abprs]-[A-Za-z0-9-]{10,}"         # Slack
    r"|sk-(?:ant-|proj-)?[A-Za-z0-9_-]{20,}" # OpenAI / Anthropic style
    r"|AIza[0-9A-Za-z_-]{35}"                # Google API key
    r"|glpat-[A-Za-z0-9_-]{20,}"             # GitLab
    r"|eyJ[A-Za-z0-9_-]{8,}\.eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]+"  # JWT
    r")"
)


def redact(line: str) -> str:
    """Return ``line`` with anything that looks like a secret replaced by ``<redacted>``."""
    for pattern, repl in _RULES:
        line = pattern.sub(repl, line)
    return _TOKENS.sub(MASK, line)
