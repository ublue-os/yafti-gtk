"""Tests for gettext UI localization and yafti.yml locale/<lang>.yml overlay."""
import importlib.util
import os
from pathlib import Path
import sys
import tempfile
import types
import unittest
from unittest.mock import Mock, patch

import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]


def _load_app_with_env(env_overrides=None):
    gi = types.ModuleType('gi')
    gi.require_version = Mock()
    repository = types.ModuleType('gi.repository')
    repository.GLib = Mock()
    repository.Gtk = types.SimpleNamespace(Window=object, Switch=object, ScrolledWindow=object, Viewport=object)
    spec = importlib.util.spec_from_file_location('yafti_gtk_i18n_test', REPO_ROOT / 'yafti_gtk.py')
    module = importlib.util.module_from_spec(spec)
    env = dict(os.environ)
    if env_overrides:
        env.update(env_overrides)
    with patch.dict(os.environ, env, clear=True):
        with patch.dict(sys.modules, {'gi': gi, 'gi.repository': repository, 'yaml': yaml}):
            spec.loader.exec_module(module)
    return module


app = _load_app_with_env({'LC_ALL': 'C'})


class LanguageDetectionTests(unittest.TestCase):
    def test_preferred_languages_order(self):
        self.assertEqual(app.get_preferred_languages({'LC_ALL': 'pl_PL.UTF-8'}), ['pl_PL', 'pl'])
        self.assertEqual(app.get_preferred_languages({'LANG': 'de_DE@euro'}), ['de_DE', 'de'])
        self.assertEqual(
            app.get_preferred_languages({'LC_MESSAGES': 'fr_FR.UTF-8', 'LANG': 'pl_PL.UTF-8'}),
            ['fr_FR', 'fr'],
        )
        self.assertEqual(
            app.get_preferred_languages({'LANGUAGE': 'pl_PL:en_US', 'LANG': 'C.UTF-8'}),
            ['pl_PL', 'pl', 'en_US', 'en'],
        )

    def test_c_or_posix_returns_empty(self):
        self.assertEqual(app.get_preferred_languages({'LC_ALL': 'C'}), [])
        self.assertEqual(app.get_preferred_languages({'LC_ALL': 'C.UTF-8'}), [])
        self.assertEqual(app.get_preferred_languages({'LC_ALL': 'POSIX'}), [])
        self.assertEqual(app.get_preferred_languages({}), [])


class GettextCatalogTests(unittest.TestCase):
    def test_polish_catalog_loads_and_translates(self):
        translate = app.setup_i18n(locale_dir=str(REPO_ROOT / 'locale'), languages=['pl_PL', 'pl'])
        self.assertEqual(translate('Launch at startup'), 'Uruchamiaj przy starcie')
        self.assertEqual(translate('Toggle Launch at startup'), 'Przełącz uruchamianie przy starcie')
        self.assertEqual(translate('Enabled'), 'Włączono')
        self.assertEqual(translate('Disabled'), 'Wyłączono')
        self.assertEqual(translate('Not installed'), 'Nie zainstalowano')
        self.assertEqual(translate('Removed'), 'Usunięto')
        self.assertEqual(translate('Unknown'), 'Nieznany')

    def test_missing_language_falls_back_to_english(self):
        translate = app.setup_i18n(locale_dir=str(REPO_ROOT / 'locale'), languages=['xx_XX', 'xx'])
        self.assertEqual(translate('Launch at startup'), 'Launch at startup')
        self.assertEqual(translate('Enabled'), 'Enabled')

    def test_module_import_autodetects_polish(self):
        pl_app = _load_app_with_env({'LC_ALL': 'pl_PL.UTF-8'})
        self.assertIn('Wybierz', pl_app.controller_legend_text())
        self.assertIn('Wstecz', pl_app.controller_legend_text())


class YamlLocaleOverlayTests(unittest.TestCase):
    def _sample_config(self):
        return {
            'title': 'Bazzite Portal',
            'screens': [
                {
                    'title': 'System',
                    'description': 'System tweaks',
                    'actions': [
                        {
                            'id': 'sunshine',
                            'title': 'Sunshine',
                            'description': 'Game streaming host',
                            'options': [
                                {'id': 'enable', 'label': 'Enable', 'script': 'echo enable'},
                                {'id': 'disable', 'label': 'Disable', 'script': 'echo disable'},
                            ],
                        },
                        {
                            'id': 'untranslated_action',
                            'title': 'Keep English',
                            'description': 'Original description',
                        },
                    ],
                },
                {
                    'title': 'Apps',
                    'actions': [],
                },
            ],
        }

    def test_no_locale_file_keeps_original(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            cfg_path = Path(tmpdir) / 'yafti.yml'
            cfg_path.write_text('screens: []\n', encoding='utf-8')
            config = self._sample_config()
            result = app.load_yaml_locale(str(cfg_path), config, languages=['pl_PL', 'pl'])
            self.assertEqual(result['title'], 'Bazzite Portal')
            self.assertEqual(result['screens'][0]['title'], 'System')
            self.assertEqual(result['screens'][0]['actions'][0]['options'][0]['label'], 'Enable')

    def test_regional_locale_precedes_short_locale_and_merges_partially(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            cfg_path = tmp / 'yafti.yml'
            cfg_path.write_text('screens: []\n', encoding='utf-8')
            loc_dir = tmp / 'locale'
            loc_dir.mkdir()
            (loc_dir / 'pl.yml').write_text(
                yaml.safe_dump({
                    'title': 'Portal Bazzite (pl)',
                    'screens': {
                        'System': {'title': 'System PL', 'description': 'Ustawienia systemu'},
                        1: {'title': 'Aplikacje'},
                    },
                    'actions': {
                        'sunshine': {
                            'title': 'Sunshine PL',
                            'description': 'Serwer strumieniowania gier',
                            'options': {
                                'enable': 'Włącz',
                            },
                        },
                    },
                }),
                encoding='utf-8',
            )
            (loc_dir / 'pl_PL.yml').write_text(
                yaml.safe_dump({
                    'title': 'Portal Bazzite (pl_PL)',
                    'screens': {
                        'System': {'title': 'System PL_PL'},
                    },
                    'actions': {
                        'sunshine': {
                            'options': {
                                'enable': 'Włącz teraz',
                                'disable': {'label': 'Wyłącz'},
                            },
                        },
                    },
                }),
                encoding='utf-8',
            )

            config = self._sample_config()
            result = app.load_yaml_locale(str(cfg_path), config, languages=['pl_PL', 'pl'])
            self.assertEqual(result['title'], 'Portal Bazzite (pl_PL)')
            self.assertEqual(result['screens'][0]['title'], 'System PL_PL')
            # Untranslated entries gracefully stay English
            self.assertEqual(result['screens'][0]['description'], 'System tweaks')
            self.assertEqual(result['screens'][1]['title'], 'Apps')
            sunshine = result['screens'][0]['actions'][0]
            self.assertEqual(sunshine['title'], 'Sunshine')
            self.assertEqual(sunshine['options'][0]['label'], 'Włącz teraz')
            self.assertEqual(sunshine['options'][1]['label'], 'Wyłącz')
            self.assertEqual(result['screens'][0]['actions'][1]['title'], 'Keep English')

    def test_short_locale_fallback_when_regional_missing(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            cfg_path = tmp / 'yafti.yml'
            cfg_path.write_text('screens: []\n', encoding='utf-8')
            loc_dir = tmp / 'locale'
            loc_dir.mkdir()
            (loc_dir / 'pl.yml').write_text(
                yaml.safe_dump({
                    'screens': {
                        'System': {'title': 'System PL'},
                        '1': {'title': 'Aplikacje'},
                    },
                    'actions': {
                        'sunshine': {
                            'description': 'Serwer strumieniowania',
                            'options': {'enable': 'Włącz'},
                        },
                    },
                }),
                encoding='utf-8',
            )

            config = self._sample_config()
            result = app.load_yaml_locale(str(cfg_path), config, languages=['pl_PL', 'pl'])
            self.assertEqual(result['screens'][0]['title'], 'System PL')
            self.assertEqual(result['screens'][1]['title'], 'Aplikacje')
            self.assertEqual(result['screens'][0]['actions'][0]['description'], 'Serwer strumieniowania')
            self.assertEqual(result['screens'][0]['actions'][0]['options'][0]['label'], 'Włącz')
            self.assertEqual(result['screens'][0]['actions'][0]['options'][1]['label'], 'Disable')

    def test_malformed_locale_yaml_falls_back_safely(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            cfg_path = tmp / 'yafti.yml'
            cfg_path.write_text('screens: []\n', encoding='utf-8')
            loc_dir = tmp / 'locale'
            loc_dir.mkdir()
            (loc_dir / 'pl.yml').write_text('screens: [unclosed\n', encoding='utf-8')

            config = self._sample_config()
            result = app.load_yaml_locale(str(cfg_path), config, languages=['pl'])
            self.assertEqual(result['screens'][0]['title'], 'System')


class YaftiGTKStartupTests(unittest.TestCase):
    def _build_gtk_mocks(self):
        class FakeWidget:
            def __init__(self, *args, **kwargs):
                self.kwargs = kwargs
                self.text = kwargs.get('label', '')
                self.title = kwargs.get('title', '')
                self.child = None
                self.children = []
                self.pages = {}

            def set_default_size(self, *_args): pass
            def set_title(self, title): self.title = title
            def set_child(self, child): self.child = child
            def get_child(self): return self.child
            def get_first_child(self): return self.children[0] if self.children else None
            def append(self, child): self.children.append(child)
            def prepend(self, child): self.children.insert(0, child)
            def remove(self, child): self.children.remove(child)
            def connect(self, *_args): pass
            def add_controller(self, *_args): pass
            def set_margin_top(self, *_args): pass
            def set_margin_bottom(self, *_args): pass
            def set_margin_start(self, *_args): pass
            def set_margin_end(self, *_args): pass
            def set_placeholder_text(self, text): self.placeholder = text
            def set_transition_type(self, *_args): pass
            def set_transition_duration(self, *_args): pass
            def set_vexpand(self, *_args): pass
            def set_hexpand(self, *_args): pass
            def set_halign(self, *_args): pass
            def set_valign(self, *_args): pass
            def set_stack(self, *_args): pass
            def set_policy(self, *_args): pass
            def set_visible(self, *_args): pass
            def set_visible_child_name(self, *_args): pass
            def get_visible_child_name(self): return 'tabs'
            def set_wrap(self, *_args): pass
            def set_xalign(self, *_args): pass
            def set_max_width_chars(self, *_args): pass
            def set_size_request(self, *_args): pass
            def set_markup(self, markup): self.markup = markup
            def set_text(self, text): self.text = text
            def get_text(self): return self.text
            def set_active(self, *_args): pass
            def set_tooltip_text(self, text): self.tooltip = text
            def add_css_class(self, *_args): pass
            def add_titled(self, page, name, title): self.pages[name] = (page, title)
            def add_named(self, page, name): self.pages[name] = page

        class FakeWindow(FakeWidget):
            pass

        gtk = types.SimpleNamespace(
            Window=FakeWindow,
            Box=FakeWidget,
            SearchEntry=FakeWidget,
            Stack=FakeWidget,
            StackSwitcher=FakeWidget,
            ScrolledWindow=FakeWidget,
            Label=FakeWidget,
            Switch=FakeWidget,
            Button=FakeWidget,
            Frame=FakeWidget,
            EventControllerFocus=types.SimpleNamespace(new=lambda: FakeWidget()),
            Orientation=types.SimpleNamespace(VERTICAL=0, HORIZONTAL=1),
            PolicyType=types.SimpleNamespace(AUTOMATIC=0),
            StackTransitionType=types.SimpleNamespace(SLIDE_LEFT_RIGHT=0, CROSSFADE=0),
            Align=types.SimpleNamespace(CENTER=0, FILL=1),
        )
        glib = types.SimpleNamespace(
            idle_add=lambda *_args, **_kwargs: 0,
            timeout_add=lambda *_args, **_kwargs: 0,
            markup_escape_text=lambda text: text,
            SOURCE_CONTINUE=True,
            SOURCE_REMOVE=False,
        )
        return gtk, glib

    def test_window_initializes_with_and_without_locale_file(self):
        gtk, glib = self._build_gtk_mocks()
        gi = types.ModuleType('gi')
        gi.require_version = Mock()
        repository = types.ModuleType('gi.repository')
        repository.GLib = glib
        repository.Gtk = gtk
        spec = importlib.util.spec_from_file_location('yafti_gtk_startup_test', REPO_ROOT / 'yafti_gtk.py')
        module = importlib.util.module_from_spec(spec)
        with patch.dict(os.environ, {'LC_ALL': 'pl_PL.UTF-8'}, clear=True):
            with patch.dict(sys.modules, {'gi': gi, 'gi.repository': repository, 'yaml': yaml}):
                spec.loader.exec_module(module)

            sample_yml = {
                'screens': [
                    {
                        'title': 'System',
                        'actions': [
                            {'id': 'sunshine', 'title': 'Sunshine', 'status_script': 'echo enable'},
                        ],
                    },
                ],
            }
            with tempfile.TemporaryDirectory() as tmpdir:
                tmp = Path(tmpdir)
                cfg = tmp / 'yafti.yml'
                cfg.write_text(yaml.safe_dump(sample_yml), encoding='utf-8')

                # Without locale/<lang>.yml
                win_no_loc = module.YaftiGTK(str(cfg))
                self.assertEqual(win_no_loc.title, 'Bazzite Portal')
                self.assertIn('System', win_no_loc.page_actions_map)
                self.assertEqual(win_no_loc.startup_controller_glyph.tooltip, 'Przełącz uruchamianie przy starcie')
                self.assertEqual(win_no_loc.action_status_widgets['sunshine'].text, '⏳ Sprawdzanie...')

                # With locale/pl.yml
                loc_dir = tmp / 'locale'
                loc_dir.mkdir()
                (loc_dir / 'pl.yml').write_text(
                    yaml.safe_dump({
                        'title': 'Portal Bazzite',
                        'screens': {'System': {'title': 'System PL'}},
                        'actions': {'sunshine': {'title': 'Sunshine PL'}},
                    }),
                    encoding='utf-8',
                )
                win_with_loc = module.YaftiGTK(str(cfg))
                self.assertEqual(win_with_loc.title, 'Portal Bazzite')
                self.assertIn('System PL', win_with_loc.page_actions_map)
                self.assertEqual(win_with_loc.page_actions_map['System PL'][0]['title'], 'Sunshine PL')


if __name__ == '__main__':
    unittest.main()
