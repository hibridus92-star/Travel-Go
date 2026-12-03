"""Console: the only place that reads from the keyboard and writes to the screen."""
from typing import Callable


class ConsoleClosedError(Exception):
    """Raised when there is no more input (for example Ctrl+Z and Enter on Windows)."""


class Console:
    def __init__(self, input_fn: Callable[[str], str] | None = None,
                 output_fn: Callable[[str], None] | None = None) -> None:
        # The functions can be replaced, which is how the tests type for the user. The real ones
        # are looked up when the console is created, not when this file is read.
        self._input: Callable[[str], str] = input if input_fn is None else input_fn
        self._output: Callable[[str], None] = print if output_fn is None else output_fn

    def say(self, text: str = "") -> None:
        self._output(text)

    def ask(self, prompt: str) -> str:
        """Show the prompt and return what was typed, without surrounding spaces."""
        try:
            return self._input(prompt).strip()
        except EOFError:
            raise ConsoleClosedError() from None
