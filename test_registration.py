import json
import unittest
from concurrent.futures import Future
from unittest.mock import Mock, patch

import requests
import transfer
from sniper_gui import SniperApp
from test_transfer import CONFIG, NAME, NEW, OLD, response


def section(code, subject="VNH076", name=None, count=12):
    return {"maHocPhan": code, "maMonHoc": subject, "tenMonHoc": name,
            "siSo": count, "soLuongDuKien": 28}


class RegistrationTests(unittest.TestCase):
    def setUp(self):
        self.app = object.__new__(SniperApp)
        self.app.root = Mock()
        self.app.log = Mock()
        self.app.info_text = Mock()
        self.app.targets = []
        self.app.catalog = {}
        self.app._lookup_names = Mock()
        self.app.is_running = False
        self.session = Mock()

    def add(self, subject="VNH076", code=""):
        self.app.t_subject_id = Mock()
        self.app.t_subject_id.get.return_value = subject
        self.app.t_class_id = Mock()
        self.app.t_class_id.get.return_value = code
        self.app.tree = Mock()
        self.app.tree.get_children.return_value = ["row"]
        self.app._refresh_tree = Mock()
        self.app.add_target()

    def poll(self, *snapshots):
        remaining = iter(snapshots)
        self.app.is_running = True

        def submit(url, **kwargs):
            if url == CONFIG["URL_GET_DATA"]:
                return response(next(remaining))
            return Mock(status_code=200, text='{"maLoaiDky":1,"isSuccess":true}')

        self.session.post.side_effect = submit
        with patch("sniper_gui.time.sleep", side_effect=[None] * len(snapshots) + [AssertionError("extra poll")]):
            self.app._registration_loop(self.session, dict(CONFIG, DELAY=1))
        return [call.kwargs["data"] for call in self.session.post.call_args_list
                if call.args[0].startswith(CONFIG["URL_REGISTER"] + "?")]

    def test_code_only_uses_vietnamese_name_from_selected_section(self):
        self.add(" vnh076 ")
        self.assertEqual(self.app.targets, [{"ma_mon": "VNH076", "ma_lop_hp": ""}])
        names = json.dumps({"vi": NAME, "en": "Special English"})
        forms = self.poll({"fullDataKH": [section(OLD, name="Khác", count=28), section(NEW, name=names)]})
        self.assertEqual(len(forms), 1)
        self.assertEqual(forms[0]["hocPhan"], NEW)
        self.assertEqual(forms[0]["filter[maMonHoc]"], "VNH076")
        self.assertEqual(forms[0]["filter[tenMonHoc]"], NAME)
        self.assertEqual(self.session.post.call_count, 2)
        self.assertFalse(self.app.targets)

    def test_same_snapshot_resolves_two_names_and_optional_section(self):
        self.add(code=NEW.lower())
        self.add("VNH063")
        other = "2620VNH063L01"
        forms = self.poll({"monHocKH": [{"maMonHoc": "VNH076", "tenMonHoc": {"vi": NAME}}],
                           "fullDataKH": [section(OLD), section(NEW), section(other, "VNH063", "Giáo dục Việt Nam")]})
        self.assertEqual({form["hocPhan"]: form["filter[tenMonHoc]"] for form in forms},
                         {NEW: NAME, other: "Giáo dục Việt Nam"})
        self.assertEqual(self.session.post.call_count, 3)

    def test_missing_name_waits_without_submitting_empty_or_unrelated_name(self):
        self.add()
        forms = self.poll({"fullDataKH": [section(OLD), section("2620VNH063L01", "VNH063", "Môn khác")]},
                          {"fullDataKH": [section(OLD, name=NAME)]})
        self.assertEqual([form["filter[tenMonHoc]"] for form in forms], [NAME])
        self.assertEqual(self.session.post.call_args_list[1].args[0], CONFIG["URL_GET_DATA"])

    def test_name_loaded_while_full_is_available_when_seat_opens(self):
        self.add()
        forms = self.poll({"fullDataKH": [section(OLD, name=NAME, count=28)]},
                          {"fullDataKH": [section(OLD)]})
        self.assertEqual(forms[0]["filter[tenMonHoc]"], NAME)


class NameLookupTests(unittest.TestCase):
    def setUp(self):
        app = self.app = object.__new__(SniperApp)
        app.targets = []
        app.catalog = {}
        app.catalog_job = None
        app.is_running = False
        app.root = Mock()
        app.log = Mock()
        app.tree = Mock()
        app.tree.get_children.side_effect = lambda: list(range(len(app.targets)))
        app.t_subject_id = Mock()
        app.t_class_id = Mock()
        app.t_class_id.get.return_value = ""
        app._request_config = Mock(return_value=CONFIG)
        app._refresh_tree = Mock()
        app._sync_delete = Mock()
        app.transfer_worker = Mock()
        self.job = Future()
        app.transfer_worker.submit.return_value = self.job

    def add(self, code):
        self.app.t_subject_id.get.return_value = code
        self.app.add_target()

    def finish(self):
        self.app.root.after.call_args.args[1]()

    def test_concurrent_adds_and_cached_subject_share_one_read(self):
        self.add("VNH076")
        self.add("VNH063")
        self.job.set_result({"VNH076": NAME, "VNH063": "Giáo dục Việt Nam", "VNH064": "Kiến trúc"})
        self.finish()
        self.add("VNH064")
        self.app.transfer_worker.submit.assert_called_once_with(transfer.fetch_catalog, CONFIG)
        self.assertEqual([t["ten_mon_full"] for t in self.app.targets], [NAME, "Giáo dục Việt Nam", "Kiến trúc"])
        self.app.tree.set.assert_any_call(0, "full_name", NAME)
        self.assertFalse(self.app.is_running)

    def test_catalog_only_reads_course_data_and_accepts_localized_names(self):
        with patch("transfer.session_for") as factory:
            session = factory.return_value.__enter__.return_value
            session.post.return_value = response({"monHocKH": [{"maMonHoc": "VNH076", "tenMonHoc": {"vi": NAME}}],
                                                  "fullDataKH": [section(NEW, "VNH063", "Giáo dục Việt Nam")]})
            self.assertEqual(transfer.fetch_catalog(CONFIG), {"VNH076": NAME, "VNH063": "Giáo dục Việt Nam"})
            self.assertEqual(session.post.call_count, 1)
            self.assertEqual(session.post.call_args.args[0], CONFIG["URL_GET_DATA"])
            session.put.assert_not_called()

    def test_busy_does_not_drop_row_and_retry_fills_name(self):
        self.add("VNH076")
        self.job.set_exception(transfer.Busy(queued=True))
        self.finish()
        self.assertEqual(self.app.targets[0]["ma_mon"], "VNH076")
        self.assertIn("queued", self.app.log.call_args.args[0])
        self.app.transfer_worker.submit.return_value = Future()
        self.app._lookup_names()
        self.app.catalog_job.set_result({"VNH076": NAME})
        self.finish()
        self.assertEqual(self.app.targets[0]["ten_mon_full"], NAME)

    def test_old_lookup_ignored_after_settings_change(self):
        self.add("VNH076")
        self.job.set_running_or_notify_cancel()
        self.app._reset_transfer = Mock()
        self.app._settings_changed()
        self.job.set_result({"VNH076": NAME})
        self.finish()
        self.assertNotIn("ten_mon_full", self.app.targets[0])
        self.assertFalse(self.app.catalog)

    def test_load_errors_are_specific_and_do_not_echo_cookie(self):
        for error, phrase in [(requests.exceptions.InvalidHeader("secret"), "Cookie"),
                              (requests.Timeout("secret"), "thời gian chờ"),
                              (requests.ConnectionError("secret"), "kết nối"),
                              (requests.exceptions.SSLError("secret"), "HTTPS")]:
            message = transfer.error_message(error)
            self.assertIn(phrase, message)
            self.assertNotIn("secret", message)
        with self.assertRaisesRegex(transfer.TransferError, "hết hạn"):
            transfer.response_data(response({"error": {"reason": "end session"}}))
