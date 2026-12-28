import json
import threading
import unittest
from unittest.mock import Mock

import requests

import transfer


OLD = "2620VNH076L01"
NEW = "2620VNH076L02"
NAME = "Anh văn chuyên ngành Việt Nam học 1"
CONFIG = {"CONFIG_ID": "2065", "NAM_HOC": "2026 - 2027", "HOC_KY": "2",
          "URL_GET_DATA": "https://example.invalid/get-data",
          "URL_REGISTER": "https://example.invalid/dang-ky-hoc-phan"}


def data(code):
    return {"hocPhanDangKy": [{"maHocPhan": code, "maMonHoc": "VNH076", "tenMonHoc": NAME}],
            "classes": [{"maHocPhan": NEW, "maMonHoc": "VNH076", "siSo": 10, "soLuongDuKien": 28}]}


def response(body, status=200):
    result = Mock(status_code=status, headers={})
    result.json.return_value = body
    return result


class TransferTests(unittest.TestCase):
    def setUp(self):
        self.session = Mock()
        self.exchange = Mock()
        self.session.post.side_effect = self.exchange
        self.session.put.side_effect = self.exchange
        self.source = transfer.registered(data(OLD))[OLD]
        self.conflict = Mock(return_value=False)

    def submit(self):
        return transfer.submit_transfer(self.session, CONFIG, self.source, NEW, self.conflict)

    def test_load_enrolled_retries_only_reads_until_success(self):
        limited = response({}, 429)
        limited.headers["Retry-After"] = "95"
        self.exchange.side_effect = [response({"queued": True}), limited, response({}, 503), response(data(OLD))]
        stop = Mock()
        stop.is_set.return_value = stop.wait.return_value = False
        self.assertEqual(transfer.load_enrolled(self.session, CONFIG, stop, Mock()), data(OLD))
        self.assertEqual([c.args[0] for c in stop.wait.call_args_list], [30, 95, 120])
        self.assertEqual(self.submissions(), 0)

    def test_load_enrolled_cancel_and_login_failure(self):
        self.exchange.side_effect = [response({}, 503), response({}, 401)]
        stop = Mock()
        stop.is_set.return_value = False
        stop.wait.return_value = True
        self.assertIsNone(transfer.load_enrolled(self.session, CONFIG, stop, Mock()))
        with self.assertRaisesRegex(transfer.TransferError, "401"):
            transfer.load_enrolled(self.session, CONFIG, stop, Mock())
        self.assertEqual(stop.wait.call_count, 1)

    def test_localized_course_names_in_table_and_transfer_form(self):
        names = {"vi": NAME, "en": "Special English for Vietnamese Studies 1"}
        for raw in (names, json.dumps(names, ensure_ascii=False), str(names), NAME):
            with self.subTest(raw=raw):
                state = data(OLD)
                state["hocPhanDangKy"][0]["tenMonHoc"] = raw
                self.assertEqual(transfer.registered(state)[OLD], self.source)
                self.assertEqual(transfer.course_filters(CONFIG, "VNH076", raw)["filter[tenMonHoc]"], NAME)

    def test_name_fallback_uses_other_class_data_or_english(self):
        state = data(OLD)
        state["hocPhanDangKy"][0]["tenMonHoc"] = {"vi": "", "en": None}
        state["classes"][0]["tenMonHoc"] = {"vi": NAME}
        self.assertEqual(transfer.registered(state)[OLD].name, NAME)
        self.assertEqual(transfer.course_name('{"vi":"  ","en":"Architecture"}'), "Architecture")

    def watch(self, replies, stop=None):
        self.exchange.side_effect = replies
        self.stop = stop or Mock()
        if stop is None:
            self.stop.is_set.return_value = False
            self.stop.wait.return_value = False
        self.update = Mock()
        return transfer.watch_transfers(self.session, {**CONFIG, "DELAY": 2}, [(self.source, NEW)],
                                        self.conflict, self.stop, Mock(), self.update)

    def submissions(self):
        return sum(call.args[0] == CONFIG["URL_REGISTER"] for call in self.exchange.call_args_list)

    def test_watch_waits_for_seat_and_stops_after_success(self):
        full = data(OLD)
        full["classes"][0]["siSo"] = 28
        after = self.watch([response(full), response(full), response(data(OLD)), response({}), response(data(NEW))])
        self.assertEqual(after, data(NEW))
        self.assertEqual([call.args[0] for call in self.stop.wait.call_args_list], [2, 2])
        self.assertEqual(self.submissions(), 1)

    def test_wait_after_busy_submit_and_recheck_before_retry(self):
        limited = response({}, 429)
        limited.headers["Retry-After"] = "95"
        after = self.watch([limited, response(data(OLD)), response({"message": "Đang đầy lượt truy cập"}),
                            response(data(OLD)), response({}), response({}, 503), response(data(NEW))])
        self.assertEqual(after, data(NEW))
        self.assertEqual([call.args[0] for call in self.stop.wait.call_args_list], [95, 60, 120])
        self.assertEqual(self.submissions(), 2)

    def test_watch_does_not_duplicate_uncertain_transfer(self):
        after = self.watch([response(data(OLD)), requests.Timeout(), response({}, 503), response(data(NEW))])
        self.assertEqual(after, data(NEW))
        self.assertEqual(self.submissions(), 1)

    def test_stop_while_checking_prevents_submit(self):
        stop = threading.Event()

        def cancel(*args, **kwargs):
            stop.set()
            return response(data(OLD))

        self.watch(cancel, stop)
        self.assertEqual(self.submissions(), 0)

    def test_stop_during_submission_checks_result_once(self):
        stop = threading.Event()
        replies = iter([response(data(OLD)), response({}), response(data(NEW))])

        def cancel(url, **kwargs):
            if url == CONFIG["URL_REGISTER"]:
                stop.set()
            return next(replies)

        self.assertEqual(self.watch(cancel, stop), data(NEW))
        self.assertEqual(self.submissions(), 1)

    def test_watch_isolates_conflict_and_stops_on_expired_login(self):
        self.conflict.return_value = True
        self.watch([response(data(OLD))])
        self.assertFalse(self.update.call_args.args[2])
        with self.assertRaises(transfer.TransferError):
            self.watch([response({}, 401)])
        self.assertEqual(self.submissions(), 0)

    def test_one_snapshot_checks_all_classes_and_removes_only_verified_swaps(self):
        other = transfer.Section("2620VNH063L01", "VNH063", "Giáo dục Việt Nam")
        dest = "2620VNH063L02"

        def snapshot(first, second, full=False):
            state = data(first)
            state["hocPhanDangKy"].append({"maHocPhan": second, "maMonHoc": other.subject, "tenMonHoc": other.name})
            state["classes"].append({"maHocPhan": dest, "maMonHoc": other.subject, "siSo": 7, "soLuongDuKien": 30})
            if full:
                state["classes"][0]["siSo"] = 28
            return response(state)

        self.exchange.side_effect = [
            snapshot(OLD, other.code, True), response({}), snapshot(OLD, dest),
            response({}), snapshot(NEW, dest)
        ]
        updates = Mock()
        transfer.watch_transfers(self.session, {**CONFIG, "DELAY": 2},
                                 [(self.source, NEW), (other, dest)], self.conflict,
                                 threading.Event(), Mock(), updates)
        verified = [call.args[0] for call in updates.call_args_list if call.args[2]]
        self.assertEqual(verified, [other, self.source])
        self.assertEqual(self.submissions(), 2)
        self.assertEqual(self.exchange.call_count, 5)
        self.assertEqual(self.conflict.call_args.args[1]["hocPhanDangKy"][1]["maHocPhan"], dest)

    def test_busy_submit_with_changed_registration_does_not_repeat(self):
        self.watch([response(data(OLD)), response({}, 503), response(data(NEW))])
        self.assertEqual(self.submissions(), 1)

    def test_queued_portal_waits_before_reading_classes_again(self):
        self.watch([response({"queued": True}), response(data(OLD)), response({}), response(data(NEW))])
        self.stop.wait.assert_called_once_with(30)
        self.assertEqual([call[0] for call in self.session.method_calls], ["post", "post", "put", "post"])
        self.assertEqual(self.session.post.call_args.kwargs["data"]["isCheckQueue"], "false")

    def test_watch_continues_after_losing_last_seat(self):
        after = self.watch([response(data(OLD)), response({"message": "Lớp đã đủ sĩ số"}),
                            response(data(OLD)), response(data(OLD)), response({}), response(data(NEW))])
        self.assertEqual(after, data(NEW))
        self.assertEqual(self.submissions(), 2)

    def test_exact_transfer_form_and_readback(self):
        self.exchange.side_effect = [response(data(OLD)), response({}), response(data(NEW))]
        self.assertEqual(self.submit(), data(NEW))
        self.conflict.assert_called_once_with(NEW, data(OLD), exclude=OLD)
        self.assertEqual([call[0] for call in self.session.method_calls], ["post", "put", "post"])
        self.assertFalse(self.session.put.call_args.kwargs["allow_redirects"])
        calls = self.exchange.call_args_list
        self.assertEqual([call.args[0] for call in calls],
                         [CONFIG["URL_GET_DATA"], CONFIG["URL_REGISTER"], CONFIG["URL_GET_DATA"]])
        self.assertEqual(calls[1].kwargs["data"], {
            "currHocPhan": OLD, "newHocPhan": NEW, "filter[cauHinh][id]": "2065",
            "filter[cauHinh][namHoc]": "2026 - 2027", "filter[cauHinh][hocKy]": "2",
            "filter[maMonHoc]": "VNH076", "filter[isHocVuot]": "false",
            "filter[loaiMonHoc]": "0", "filter[tkbSoLuongDuKienMax]": "200",
            "filter[tenMonHoc]": NAME, "filter[theoKeHoach]": "true",
        })

    def test_stale_or_full_class_blocks_submission(self):
        full = data(OLD)
        full["classes"][0]["siSo"] = 28
        for before in [data(NEW), full]:
            self.exchange.reset_mock()
            self.exchange.return_value = response(before)
            with self.assertRaises(transfer.TransferError):
                self.submit()
            self.assertEqual(self.exchange.call_count, 1)

    def test_no_retry_after_throttling_or_timeout(self):
        for result in [response({}, 429), response({"message": "Đang đầy lượt truy cập"}), requests.Timeout()]:
            self.exchange.reset_mock()
            self.exchange.side_effect = [response(data(OLD)), result]
            with self.assertRaises(transfer.TransferError):
                self.submit()
            self.assertEqual(self.exchange.call_count, 2)

    def test_response_marker_alone_is_not_success(self):
        self.exchange.side_effect = [response(data(OLD)), response({"maLoaiDky": 1}), response(data(OLD))]
        with self.assertRaisesRegex(transfer.TransferError, "HTTP 200 · Cổng trường không kèm thông báo") as err:
            self.submit()
        self.assertIn(OLD, str(err.exception))
        self.assertEqual(self.submissions(), 1)

    def test_portal_error_is_visible_after_readback(self):
        reason = "Lớp không nhận sinh viên ngoài khoa."
        for body in ({"error": {"message": {"vi": reason}}}, {"data": {"errors": [reason]}},
                     {"error": json.dumps({"detail": reason})}, reason):
            with self.subTest(body=body):
                self.exchange.side_effect = [response(data(OLD)), response(body), response(data(OLD))]
                with self.assertRaisesRegex(transfer.TransferError, reason):
                    self.submit()

    def test_watch_reports_nested_error_and_keeps_unverified_pair(self):
        self.watch([response(data(OLD)), response({"error": {"msg": "Ngoài thời gian chuyển lớp"}}),
                    response(data(OLD))])
        _, status, verified = self.update.call_args.args
        self.assertFalse(verified)
        self.assertIn("Ngoài thời gian chuyển lớp", status)
        self.assertEqual(self.submissions(), 1)

    def test_manual_distinguishes_preflight_and_failed_readback(self):
        self.exchange.side_effect = [response({}, 401)]
        with self.assertRaisesRegex(transfer.TransferError, "Chưa gửi.*401"):
            self.submit()
        self.assertEqual(self.submissions(), 0)
        self.exchange.side_effect = [response(data(OLD)), response({}), response({}, 503)]
        with self.assertRaisesRegex(transfer.TransferError, "Đã gửi.*Không xác minh.*quá tải"):
            self.submit()
        self.assertEqual(self.submissions(), 1)

    def test_avoids_logging_raw_responses_and_session_values(self):
        for body in ({"error": "Cookie: secret"}, {"token": "secret"}, "<html>secret</html>"):
            _, detail = transfer.response_data(response(body))
            self.assertNotIn("secret", detail)
