"""Check that trusted web links open in the system browser."""
from pathlib import Path
from types import SimpleNamespace
import sys
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import webchat as w


class ResultLinks(unittest.TestCase):
    def setUp(self):
        self.result = w.Result.__new__(w.Result)
        self.result.visible = True
        self.result.finished = False

    def decision(self, uri, navigation_type, user_gesture=True):
        action = SimpleNamespace(
            get_navigation_type=Mock(return_value=navigation_type),
            is_user_gesture=Mock(return_value=user_gesture),
            get_request=Mock(return_value=SimpleNamespace(get_uri=Mock(return_value=uri))),
        )
        decision = Mock()
        decision.get_navigation_action.return_value = action
        return decision

    def test_trusted_http_and_https_links_open_externally(self):
        for uri, kind in (("http://example.com/path", w.WebKit2.PolicyDecisionType.NAVIGATION_ACTION),
                          ("https://example.com/path", w.WebKit2.PolicyDecisionType.NEW_WINDOW_ACTION)):
            with self.subTest(uri=uri), patch.object(w.Gio.AppInfo, "launch_default_for_uri") as launch:
                decision = self.decision(uri, w.WebKit2.NavigationType.LINK_CLICKED)
                handled = self.result.navigation(None, decision, kind)
                self.assertTrue(handled)
                launch.assert_called_once_with(uri, None)
                decision.ignore.assert_called_once_with()

    def test_unsafe_link_is_ignored_without_launch(self):
        for uri in ("javascript:alert(1)", "file:///etc/passwd", "data:text/html,unsafe"):
            with self.subTest(uri=uri), patch.object(w.Gio.AppInfo, "launch_default_for_uri") as launch:
                decision = self.decision(uri, w.WebKit2.NavigationType.LINK_CLICKED)
                handled = self.result.navigation(
                    None, decision, w.WebKit2.PolicyDecisionType.NAVIGATION_ACTION)
                self.assertTrue(handled)
                launch.assert_not_called()
                decision.ignore.assert_called_once_with()

    def test_untrusted_link_is_ignored_without_launch(self):
        uri = "https://example.com/path"
        with patch.object(w.Gio.AppInfo, "launch_default_for_uri") as launch:
            decision = self.decision(uri, w.WebKit2.NavigationType.LINK_CLICKED,
                                     user_gesture=False)
            handled = self.result.navigation(
                None, decision, w.WebKit2.PolicyDecisionType.NAVIGATION_ACTION)
            self.assertTrue(handled)
            launch.assert_not_called()
            decision.ignore.assert_called_once_with()

    def test_other_navigation_action_is_not_intercepted(self):
        with patch.object(w.Gio.AppInfo, "launch_default_for_uri") as launch:
            decision = self.decision("https://example.com/path", w.WebKit2.NavigationType.OTHER)
            handled = self.result.navigation(
                None, decision, w.WebKit2.PolicyDecisionType.NAVIGATION_ACTION)
            self.assertFalse(handled)
            launch.assert_not_called()
            decision.ignore.assert_not_called()
