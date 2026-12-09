"""Tests for options that match the current status; no GI/GTK install needed."""
import types
import unittest
from unittest.mock import Mock, patch

import test_controller
from test_controller import Widget, app


class FakeButton(Widget):
    def __init__(self, label):
        super().__init__()
        self.label = label
        self.handlers = []

    def connect(self, _signal, handler):
        self.handlers.append(handler)

    def click(self):
        for handler in self.handlers:
            handler(self)

    def grab_focus(self):
        self.focused = True


class FakeContainer:
    def __init__(self, *_args, **_kwargs):
        self.children = []

    def append(self, child):
        self.children.append(child)

    def __getattr__(self, _name):
        return Mock()


def fake_gtk():
    buttons = []

    def button(label):
        widget = FakeButton(label)
        buttons.append(widget)
        return widget

    gtk = types.SimpleNamespace(
        Dialog=lambda **_kwargs: Mock(),
        Box=FakeContainer,
        Label=lambda **_kwargs: Mock(),
        Button=button,
        Orientation=types.SimpleNamespace(VERTICAL=1),
    )
    return gtk, buttons


class CurrentOptionTests(unittest.TestCase):
    def setUp(self):
        nav = test_controller.NavigationTests()
        nav.setUp()
        self.window = nav.window
        self.install = {'id': 'install', 'label': 'Install', 'script': 'ujust install-openrgb'}
        self.uninstall = {'id': 'uninstall', 'label': 'Uninstall', 'script': 'ujust remove-openrgb'}
        self.state = {'action': {'id': 'openrgb'}, 'status_token': 'install'}
        self.window.run_option = Mock()

    def test_initial_focus_skips_current_option(self):
        install, uninstall, close = object(), object(), object()
        buttons = [(install, self.install), (uninstall, self.uninstall)]
        self.assertIs(self.window.initial_dialog_focus(buttons, 'install', close), uninstall)
        self.assertIs(self.window.initial_dialog_focus(buttons, 'uninstall', close), install)

    def test_initial_focus_falls_back_to_close(self):
        install, close = object(), object()
        self.assertIs(self.window.initial_dialog_focus([(install, self.install)], 'install', close), close)

    def test_initial_focus_with_unknown_status_uses_first_option(self):
        install, uninstall, close = object(), object(), object()
        buttons = [(install, self.install), (uninstall, self.uninstall)]
        self.assertIs(self.window.initial_dialog_focus(buttons, 'unknown', close), install)
        self.assertIs(self.window.initial_dialog_focus(buttons, None, close), install)

    def test_other_option_runs_without_confirmation(self):
        with patch.object(app, 'show_confirm_dialog') as confirm:
            self.window.on_option_clicked(None, self.state, self.uninstall)
        confirm.assert_not_called()
        self.window.run_option.assert_called_once_with(self.state, self.uninstall)

    def test_current_option_asks_before_running(self):
        with patch.object(app, 'show_confirm_dialog') as confirm:
            self.window.on_option_clicked(None, self.state, self.install)
        self.window.run_option.assert_not_called()
        confirm.assert_called_once()
        on_confirm = confirm.call_args.args[4]
        on_confirm()
        self.window.run_option.assert_called_once_with(self.state, self.install)

    def test_status_match_ignores_case_and_whitespace(self):
        self.state['status_token'] = ' INSTALL\n'
        with patch.object(app, 'show_confirm_dialog') as confirm:
            self.window.on_option_clicked(None, self.state, self.install)
        confirm.assert_called_once()
        self.window.run_option.assert_not_called()

    def test_unknown_status_runs_without_confirmation(self):
        self.state['status_token'] = 'unknown'
        with patch.object(app, 'show_confirm_dialog') as confirm:
            self.window.on_option_clicked(None, self.state, self.install)
        confirm.assert_not_called()
        self.window.run_option.assert_called_once_with(self.state, self.install)

    def test_confirm_dialog_focuses_cancel_and_only_confirm_runs(self):
        gtk, buttons = fake_gtk()
        on_confirm = Mock()
        with patch.object(app, 'Gtk', gtk):
            dialog = app.show_confirm_dialog(self.window, 'Title', 'Message', 'Run again', on_confirm)
        cancel, run = buttons
        self.assertEqual((cancel.label, run.label), ('Cancel', 'Run again'))
        self.assertTrue(getattr(cancel, 'focused', False))
        self.assertEqual(self.window.controller_dialogs[-1]['targets'], [cancel, run])

        cancel.click()
        on_confirm.assert_not_called()
        dialog.destroy.assert_called_once()

        with patch.object(app, 'Gtk', gtk):
            dialog = app.show_confirm_dialog(self.window, 'Title', 'Message', 'Run again', on_confirm)
        buttons[-1].click()
        on_confirm.assert_called_once()
        dialog.destroy.assert_called_once()


if __name__ == '__main__':
    unittest.main()
