from __future__ import annotations

from mulita.core.events import EventSource
from mulita.services.operation_events import operation

import logging
import os
from typing import Callable

from mulita.core.commands import CommandFactory
from mulita.core.messages import message
from mulita.core.errors import CommandFailedError
from mulita.core.models import CommandResult
from mulita.core.ports import CommandRunner
from mulita.version import UPDATE_BRANCH

log = logging.getLogger(__name__)

KeyboardListener = Callable[[bool], None]


class MaintenanceService(EventSource):

    def __init__(self, runner: CommandRunner, commands: CommandFactory,
                 repository_dir: str, service_name: str,
                 update_remote: str = 'origin', update_branch: str = UPDATE_BRANCH, installation_user: str = '',
                 before_shutdown: Callable[[], None] | None = None):
        self._runner = runner
        self._commands = commands
        self._repository_dir = repository_dir
        self._service_name = service_name
        self._update_remote = update_remote
        self._update_branch = update_branch
        self._installation_user = installation_user
        self._before_shutdown = before_shutdown or (lambda: None)

    def run_final_action(self, action):
        """Drain the final operation's own events before its UI callback can exec."""
        try:
            return action()
        finally:
            self._before_shutdown()

    @operation('update')
    def update(self) -> CommandResult:
        user = (self._installation_user if hasattr(os, 'geteuid') and os.geteuid() == 0 else '')
        argv = self._commands.update(self._repository_dir, self._update_remote, self._update_branch, user)
        return self._checked(argv, 'No se pudo actualizar')

    @operation('restart')
    def reset(self) -> CommandResult | None:
        """Con systemd, pide el reinicio del servicio. Sin systemd, None: el proceso se reemplaza."""
        self._before_shutdown()
        if not os.environ.get('INVOCATION_ID'):
            return None
        return self._checked(self._commands.restart_service(self._service_name), 'No se pudo reiniciar')

    @operation('poweroff')
    def poweroff(self) -> CommandResult:
        self._before_shutdown()
        return self._checked(self._commands.poweroff(), 'No se pudo apagar')

    def _checked(self, argv: list[str], error_message: str) -> CommandResult:
        result = self._runner.run(argv)
        if not result.ok:
            raise CommandFailedError(message('commandFailure', message=error_message, detail=result.text), result)
        return result


class KeyboardService:
    """Un solo teclado en pantalla compartido por todas las barras superiores."""

    def __init__(self, runner: CommandRunner, commands: CommandFactory):
        self._runner = runner
        self._commands = commands
        self._visible = False
        self._listeners: list[KeyboardListener] = []

    @property
    def visible(self) -> bool:
        return self._visible

    def subscribe(self, listener: KeyboardListener) -> None:
        self._listeners.append(listener)

    def toggle(self) -> None:
        if self._visible:
            self.hide()
        else:
            self.show()

    def show(self) -> None:
        if self._visible:
            return
        self._visible = True
        self._notify()
        self._runner.start(self._commands.keyboard(), on_exit=self._on_exit)

    def hide(self) -> None:
        """onboard puede haber delegado en una instancia previa, por eso killall."""
        if not self._visible:
            return
        self._visible = False
        self._notify()
        self._runner.start(self._commands.hide_keyboard())

    def _on_exit(self, code: int) -> None:
        if code != 0 and self._visible:
            self._visible = False
            self._notify()

    def _notify(self) -> None:
        for listener in self._listeners:
            listener(self.visible)


class ShareService:

    def share(self, source: str) -> None:
        log.info('Funcion share: %s', source)
