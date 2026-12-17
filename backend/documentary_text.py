"""Public document results need visible prose before they can be saved."""

import unicodedata


def has_body(text):
    # A BOM or a zero-width format character survives Python str.strip().
    # Keep such characters inside real text, but they are not prose alone.
    return isinstance(text, str) and any(
        not char.isspace() and unicodedata.category(char) not in ('Cc', 'Cf')
        for char in text
    )
