"""One login attempt, without any UI.

The window asks Login what to show next. Each call returns a Step:

    Prompt(text, secret)  ask the user and pass the answer to respond()
    Notice(text, error)   show it; call respond(None) to continue
    Started()             the session was started; the greeter should exit
    Failed(text)          authentication failed; start over with begin()
"""

from __future__ import annotations

from dataclasses import dataclass

from .greetd import AuthMessage, Greetd, GreetdError
from tulsi_i18n import _

from .sessions import Session


@dataclass(frozen=True)
class Prompt:
    text: str
    secret: bool


@dataclass(frozen=True)
class Notice:
    text: str
    error: bool


@dataclass(frozen=True)
class Started:
    pass


@dataclass(frozen=True)
class Failed:
    text: str


Step = Prompt | Notice | Started | Failed


class Login:
    def __init__(
        self,
        greetd: Greetd,
        launcher: str | None = None,
        *,
        wayland_launcher: str | None = None,
        x11_launcher: str | None = None,
    ):
        self._greetd = greetd
        self._launcher = launcher
        self._wayland_launcher = wayland_launcher
        self._x11_launcher = x11_launcher
        self._session: Session | None = None
        self._active = False

    def _launcher_for(self, session: Session) -> str:
        if session.session_type == "wayland" and self._wayland_launcher:
            return self._wayland_launcher
        if session.session_type == "x11" and self._x11_launcher:
            return self._x11_launcher
        if self._launcher:
            return self._launcher
        raise GreetdError("error", f"No session launcher configured for {session.session_type}")

    def begin(self, username: str, session: Session) -> Step:
        """Start authenticating `username` for `session`."""
        self.cancel()
        self._session = session
        self._active = True
        return self._advance(lambda: self._greetd.create_session(username))

    def respond(self, answer: str | None) -> Step:
        """Answer the last Prompt (or None after a Notice)."""
        if not self._active:
            raise RuntimeError("no login in progress")
        return self._advance(lambda: self._greetd.post_response(answer))

    def cancel(self) -> None:
        if self._active:
            self._greetd.cancel_session()
            self._active = False

    def _advance(self, request) -> Step:
        try:
            message = request()
        except GreetdError as error:
            self.cancel()
            return Failed(_failure_text(error))
        if message is not None:
            return _step_for(message)
        # Authenticated: start the chosen session.
        assert self._session is not None
        try:
            launcher = self._launcher_for(self._session)
            self._greetd.start_session(
                [launcher, self._session.exec], self._session.environment()
            )
        except GreetdError as error:
            self.cancel()
            return Failed(_("Could not start {name}: {error}").format(name=self._session.name, error=error.description))
        self._active = False
        return Started()


def _step_for(message: AuthMessage) -> Step:
    if message.needs_response:
        return Prompt(message.text.strip() or _("Password:"), message.kind == "secret")
    return Notice(message.text.strip(), message.kind == "error")


def _failure_text(error: GreetdError) -> str:
    if error.auth_failed:
        return _("Wrong user name or password.")
    return error.description
