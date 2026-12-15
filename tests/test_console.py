"""Tests for Console, the only place that talks to the keyboard and the screen."""
import getpass

import pytest

from cli.console import Console, ConsoleClosedError


def test_what_is_typed_is_returned_without_surrounding_spaces() -> None:
    assert Console(input_fn=lambda prompt: "  hello  ").ask("Name: ") == "hello"


def test_the_prompt_is_given_to_the_input_function() -> None:
    prompts: list = []

    def fake_input(prompt: str) -> str:
        prompts.append(prompt)
        return "x"

    Console(input_fn=fake_input).ask("Name: ")
    assert prompts == ["Name: "]


def test_say_sends_the_text_to_the_output_function() -> None:
    lines: list = []
    console: Console = Console(output_fn=lines.append)
    console.say("hello")
    console.say()
    assert lines == ["hello", ""]


def test_when_the_input_ends_the_console_says_so_with_its_own_error() -> None:
    def closed(prompt: str) -> str:
        raise EOFError

    with pytest.raises(ConsoleClosedError):
        Console(input_fn=closed).ask("Name: ")


def test_a_secret_is_read_with_its_own_function_and_nothing_is_trimmed() -> None:
    prompts: list = []

    def fake_secret(prompt: str) -> str:
        prompts.append(prompt)
        return "  pass 1234  "

    console: Console = Console(input_fn=lambda prompt: "visible", secret_fn=fake_secret)

    assert console.ask_secret("Password: ") == "  pass 1234  "
    assert prompts == ["Password: "]


def test_a_secret_is_never_read_with_the_visible_input() -> None:
    asked: list = []
    console: Console = Console(input_fn=lambda prompt: asked.append(prompt) or "x", secret_fn=lambda prompt: "secret")
    console.ask_secret("Password: ")
    assert asked == []


def test_when_the_input_ends_while_asking_for_a_secret_the_console_says_so_with_its_own_error() -> None:
    def closed(prompt: str) -> str:
        raise EOFError

    with pytest.raises(ConsoleClosedError):
        Console(secret_fn=closed).ask_secret("Password: ")


def test_the_real_secret_input_is_getpass(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(getpass, "getpass", lambda prompt: "from getpass")
    assert Console().ask_secret("Password: ") == "from getpass"
