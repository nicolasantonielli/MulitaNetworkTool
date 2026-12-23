from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from mulita.services.system import MaintenanceService
    from mulita.services.system import ShareService

import json
import os
import sys

from PyQt5.QtCore import pyqtProperty, pyqtSignal, pyqtSlot
from PyQt5.QtGui import QColor, QGuiApplication

from mulita.core.errors import MulitaError, ValidationError
from mulita.core.settings import Language, Settings, Theme
from mulita.core.journal_tests import TESTS
from mulita.presentation import i18n
from mulita.presentation.theme import Metrics, palette_for
from mulita.ui.qt.bridge.base import BridgeContext, Controller, TaskController
from mulita.version import __version__


class SystemController(TaskController):
    def __init__(self, ctx, maintenance: MaintenanceService, share: ShareService):
        super().__init__(ctx)
        self._maintenance = maintenance
        self._share = share


    @pyqtSlot(str)
    def copyText(self, text: str) -> None:
        if not text:
            return
        QGuiApplication.clipboard().setText(text)
        self._ctx.notifier.success(self._tr('copy'), self._tr('textCopied'))

    @pyqtProperty(str, constant=True)
    def version(self) -> str:
        return __version__

    @pyqtSlot(result=str)
    def updateMessage(self) -> str:
        return self._tr('updateBody', branch=self._ctx.config.update_branch)

    @pyqtSlot()
    def update(self) -> None:
        self._task(self._maintenance.update,
                   lambda _result: self._ctx.notifier.success(self._tr('updateWord'), self._tr('updateDone')),
                   action='updateWord', detail=self._ctx.config.update_branch)

    @pyqtSlot()
    def reset(self) -> None:
        def restarted(result) -> None:
            if result is None:
                os.execv(sys.executable, [sys.executable, *sys.argv])

        self._record('restartApp', '', 'activityStarted')
        self._ctx.dispatcher.finish_background(
            lambda: self._maintenance.run_final_action(self._maintenance.reset), restarted, self._fail)

    @pyqtSlot()
    def poweroff(self) -> None:
        self._record('powerOff', '', 'activityStarted')
        self._ctx.dispatcher.finish_background(
            lambda: self._maintenance.run_final_action(self._maintenance.poweroff), on_error=self._fail)

    @pyqtSlot(str)
    def share(self, source: str) -> None:
        self._share.share(source)
        self._ctx.notifier.info(self._tr('share'), self._tr('shareSoon'))


class SettingsController(Controller):
    """Tema, escala, idioma y brillo. El panel queda fijo en el codigo."""
    changed = pyqtSignal()

    def __init__(self, ctx: BridgeContext):
        super().__init__(ctx)
        self._brightness_error = ''
        ctx.settings.subscribe(lambda _settings: self.changed.emit())

    @property
    def _current(self) -> Settings:
        return self._ctx.settings.current

    @pyqtProperty(str, notify=changed)
    def theme(self) -> str:
        return self._current.theme.value

    @pyqtProperty('QVariantList', notify=changed)
    def themes(self) -> list[dict]:
        return [
            {'label': self._tr('themeDark'), 'value': Theme.OSCURO.value},
            {'label': self._tr('themeLight'), 'value': Theme.CLARO.value},
        ]

    @pyqtProperty(float, notify=changed)
    def uiScale(self) -> float:
        return self._current.display.ui_scale

    @pyqtProperty(int, notify=changed)
    def rotation(self) -> int:
        return self._current.display.rotation

    @pyqtSlot(int)
    def setRotation(self, angle: int) -> None:
        try:
            self._ctx.settings.set_rotation(angle)
        except MulitaError as exc:
            self._fail(exc)

    @pyqtProperty(bool, notify=changed)
    def resizeTiles(self) -> bool:
        return self._current.display.resize_tiles

    @pyqtSlot(bool)
    def setResizeTiles(self, value: bool) -> None:
        try:
            self._ctx.settings.set_resize_tiles(value)
        except MulitaError as exc:
            self._fail(exc)

    @pyqtProperty(bool, notify=changed)
    def technicalJournal(self) -> bool:
        return self._current.technical_journal

    @pyqtProperty('QVariantList', notify=changed)
    def journalTests(self):
        return [{'id': key, 'label': self._tr(label), 'enabled': key in self._current.journal_tests}
                for key, label in TESTS]

    @pyqtSlot(str, bool)
    def setJournalTest(self, test: str, enabled: bool) -> None:
        try:
            self._ctx.settings.set_journal_test(test, enabled)
        except MulitaError as exc:
            self._fail(exc)
            self.changed.emit()

    @pyqtSlot(bool)
    def setTechnicalJournal(self, enabled: bool) -> None:
        try:
            self._ctx.settings.set_technical_journal(enabled)
        except MulitaError as exc:
            self._fail(exc)
            self.changed.emit()

    @pyqtProperty(bool, notify=changed)
    def activityLogging(self) -> bool:
        return self._current.activity_logging

    @pyqtSlot(bool)
    def setActivityLogging(self, enabled: bool) -> None:
        try:
            self._ctx.settings.set_activity_logging(enabled)
        except MulitaError as exc:
            self._fail(exc)
            self.changed.emit()

    @pyqtProperty(int, notify=changed)
    def brightness(self) -> int:
        return self._current.brightness

    @pyqtProperty(bool, constant=True)
    def brightnessReady(self) -> bool:
        return self._ctx.settings.backlight_ready()

    @pyqtProperty(str, notify=changed)
    def language(self) -> str:
        return self._current.language.value

    @pyqtProperty('QVariantList', constant=True)
    def languages(self) -> list[dict]:
        return [{'label': item.label, 'value': item.value} for item in Language]

    @pyqtSlot(str)
    def setLanguage(self, value: str) -> None:
        try:
            self._ctx.settings.set_language(value)
        except MulitaError as exc:
            self._fail(exc)

    @pyqtSlot(str)
    def setTheme(self, value: str) -> None:
        try:
            self._ctx.settings.set_theme(value)
        except MulitaError as exc:
            self._fail(exc)

    @pyqtSlot(float)
    def setScale(self, value: float) -> None:
        try:
            self._ctx.settings.set_scale(value)
        except MulitaError as exc:
            self._fail(exc)

    @pyqtProperty('QVariantMap', notify=changed)
    def tileOrder(self) -> dict:
        return {'screens': [list(screen) for screen in self._current.home.screens]}

    @pyqtSlot(str)
    def setHomeScreens(self, order_json: str) -> None:
        try:
            screens = json.loads(order_json or '[]')
            self._ctx.settings.set_home_screens(screens)
        except (MulitaError, ValueError) as exc:
            self._fail(exc if isinstance(exc, MulitaError) else ValidationError(self._tr('badTileOrder')))

    @pyqtSlot()
    def resetTileOrder(self) -> None:
        try:
            self._ctx.settings.reset_tile_order()
        except MulitaError as exc:
            self._fail(exc)
            return
        self._ctx.notifier.success(self._tr('tileOrderTitle'), self._tr('tileOrderResetDone'))

    @pyqtSlot(float)
    def setBrightness(self, value: float) -> None:
        try:
            self._ctx.settings.set_brightness(value)
        except MulitaError as exc:
            message = self._render(exc)
            if message != self._brightness_error:
                self._brightness_error = message
                self._fail(exc)
            return
        self._brightness_error = ''


class I18nController(Controller):
    """Catalogo de textos. QML lo lee como `i18n.pack` y se actualiza con el idioma."""
    changed = pyqtSignal()

    def __init__(self, ctx: BridgeContext):
        super().__init__(ctx)
        self._language = ctx.settings.current.language.value
        ctx.settings.subscribe(self._apply)

    def _apply(self, settings: Settings) -> None:
        chosen = settings.language.value
        if chosen == self._language:
            return
        self._language = chosen
        self.changed.emit()

    @pyqtProperty(str, notify=changed)
    def language(self) -> str:
        return self._language

    @pyqtProperty('QVariantMap', notify=changed)
    def pack(self) -> dict[str, str]:
        return i18n.pack(self._language)


class Appearance(Controller):
    """Paleta y medidas calculadas desde la pantalla configurada. QML lo ve como `ui`."""
    changed = pyqtSignal()

    def _color(name: str, changed=changed):
        return pyqtProperty(QColor, lambda self: QColor(getattr(self._palette, name)), notify=changed)

    def _metric(name: str, kind=int, changed=changed):
        return pyqtProperty(kind, lambda self: getattr(self._metrics, name), notify=changed)

    def __init__(self, ctx: BridgeContext):
        super().__init__(ctx)
        self._load(ctx.settings.current)
        ctx.settings.subscribe(self._reload)

    def _load(self, settings: Settings) -> None:
        self._settings = settings
        self._palette = palette_for(settings.theme)
        self._metrics = Metrics.for_display(settings.display)

    def _reload(self, settings: Settings) -> None:
        self._load(settings)
        self.changed.emit()

    @pyqtProperty(bool, notify=changed)
    def dark(self) -> bool:
        return self._settings.theme is Theme.OSCURO

    @pyqtProperty(int, notify=changed)
    def windowWidth(self) -> int:
        return self._settings.display.width

    @pyqtProperty(int, notify=changed)
    def windowHeight(self) -> int:
        return self._settings.display.height

    @pyqtProperty(int, notify=changed)
    def rotation(self) -> int:
        return self._settings.display.rotation

    @pyqtProperty(bool, notify=changed)
    def fullscreen(self) -> bool:
        return self._settings.display.fullscreen and not self._ctx.config.test_mode

    @pyqtProperty(float, notify=changed)
    def pixelsPerInch(self) -> float:
        return self._settings.display.pixels_per_inch

    @pyqtProperty(str, constant=True)
    def monoFamily(self) -> str:
        return 'Consolas' if os.name == 'nt' else 'DejaVu Sans Mono'

    @pyqtProperty(bool, constant=True)
    def virtualKeyboard(self) -> bool:
        return self._ctx.config.virtual_keyboard

    background = _color('background')
    surface = _color('surface')
    surfaceAlt = _color('surface_alt')
    surfaceHigh = _color('surface_high')
    border = _color('border')
    text = _color('text')
    textMuted = _color('text_muted')
    primary = _color('primary')
    onAccent = _color('on_accent')
    success = _color('success')
    warning = _color('warning')
    danger = _color('danger')
    consoleBackground = _color('console_background')
    consoleText = _color('console_text')

    mm = _metric('mm', float)
    touch = _metric('touch')
    header = _metric('header')
    gap = _metric('gap')
    padding = _metric('padding')
    radius = _metric('radius')
    icon = _metric('icon')
    fontSmall = _metric('font_small')
    fontBody = _metric('font_body')
    fontTitle = _metric('font_title')
    fontHeading = _metric('font_heading')
    fontDisplay = _metric('font_display')

    del _color, _metric
