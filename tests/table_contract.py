"""Run a whole table of named cases in one test, so that a failure still names its row."""


def outcomes(table, call):
    """Return what `call` makes of every row and the expected last value of every row; an error names its row."""
    actual = {}
    for name, (*given, _expected) in table.items():
        try:
            actual[name] = call(*given)
        except Exception as error:
            error.add_note("table row: %s" % name)
            raise
    return actual, {name: row[-1] for name, row in table.items()}


def refusal(call, *arguments, error=ValueError, read=str, **options):
    """Return what `read` takes from the `error` that `call` raises, by default its text, or "no refusal"."""
    try:
        call(*arguments, **options)
    except error as refused:
        return read(refused)
    return "no refusal"
