"""Thread-safe background engine for USSH Sniper web app.

Reuses all portal request, validation, and transfer logic from ``transfer.py``
while isolating each browser session in memory with zero cookie persistence to disk.
"""
from __future__ import annotations

import threading
import time
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

import requests
import urllib3

import transfer

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

URL_GET_DATA = "https://hcmussh.edu.vn/api/dkmh/hoc-phan/get-data"
URL_REGISTER = "https://hcmussh.edu.vn/api/dkmh/dang-ky-hoc-phan"

MIN_REGISTER_DELAY = 0.5
MIN_WATCH_DELAY = 1.0
MAX_LOG_ITEMS = 300
MAX_SESSIONS = 200
SESSION_TTL_SECONDS = 2 * 60 * 60  # 2 hours for idle stopped sessions


def make_config(
    cookie: str,
    config_id: str,
    nam_hoc: str,
    hoc_ky: str,
    delay: float = 1.0,
) -> dict[str, Any]:
    return {
        "COOKIE": (cookie or "").strip(),
        "CONFIG_ID": (config_id or "").strip(),
        "NAM_HOC": (nam_hoc or "").strip(),
        "HOC_KY": (hoc_ky or "").strip(),
        "DELAY": max(0.0, float(delay)),
        "URL_GET_DATA": URL_GET_DATA,
        "URL_REGISTER": URL_REGISTER,
    }


def is_conflict(target_class_id: str, json_data: dict[str, Any], exclude: str | None = None) -> bool:
    """Check schedule overlap against already registered classes (same rule as desktop GUI)."""
    registered_classes = json_data.get("hocPhanDangKy", [])
    if not registered_classes:
        return False
    all_weeks = json_data.get("listDataTuanHoc", [])
    if not all_weeks:
        return False

    registered_ids = {
        code
        for row in registered_classes
        if transfer.section_code(row) != exclude
        for code in (row.get("maHocPhan"), row.get("maLopHocPhan"))
        if code
    }

    if target_class_id in registered_ids:
        return True

    target_weeks = [
        w for w in all_weeks
        if transfer.section_code(w) == target_class_id and not w.get("isNgayLe")
    ]
    registered_weeks = [
        w for w in all_weeks
        if transfer.section_code(w) in registered_ids and not w.get("isNgayLe")
    ]

    for t_week in target_weeks:
        t_start, t_end = t_week.get("ngayBatDau", 0), t_week.get("ngayKetThuc", 0)
        for r_week in registered_weeks:
            r_start, r_end = r_week.get("ngayBatDau", 0), r_week.get("ngayKetThuc", 0)
            if t_start < r_end and t_end > r_start:
                return True
    return False


def _serialize_alternatives(
    data: dict[str, Any],
    source: transfer.Section,
) -> list[dict[str, Any]]:
    try:
        options = transfer.alternatives(data, source)
    except transfer.TransferError as exc:
        return [{"error": str(exc)}]

    items: list[dict[str, Any]] = []
    for code in sorted(options):
        row = options[code]
        entry: dict[str, Any] = {
            "code": code,
            "si_so": row.get("siSo"),
            "gioi_han": row.get("soLuongDuKien"),
            "thu": row.get("thu") or "",
            "tiet": row.get("tiet") or "",
            "phong": row.get("phong") or row.get("tenPhong") or "",
            "giang_vien": row.get("giangVien") or row.get("tenGiangVien") or "",
            "available": False,
            "conflict": False,
            "error": "",
        }
        try:
            available = transfer.validate(data, source, code, allow_full=True)
            conflict = is_conflict(code, data, exclude=source.code)
            entry["available"] = available and not conflict
            entry["conflict"] = conflict
            if conflict:
                entry["error"] = "Trùng lịch với một học phần khác."
        except (transfer.TransferError, ValueError, TypeError) as exc:
            entry["error"] = str(exc)
        items.append(entry)
    return items


def serialize_transfer_snapshot(data: dict[str, Any]) -> dict[str, Any]:
    """Convert raw portal snapshot into safe, compact UI payload."""
    sections = transfer.registered(data)
    enrolled: list[dict[str, Any]] = []
    for section in sections.values():
        enrolled.append({
            "code": section.code,
            "subject": section.subject,
            "name": section.name,
            "alternatives": _serialize_alternatives(data, section),
        })
    return {
        "enrolled": enrolled,
        "catalog": transfer.course_catalog(data),
        "updated_at": datetime.now().strftime("%H:%M:%S"),
    }


def parse_watch_pairs(raw_pairs: list[dict[str, Any]]) -> list[tuple[transfer.Section, str]]:
    pairs: list[tuple[transfer.Section, str]] = []
    seen_codes: set[str] = set()
    for entry in raw_pairs:
        if not isinstance(entry, dict):
            continue
        code = str(entry.get("source") or "").strip().upper()
        target = str(entry.get("target") or "").strip().upper()
        subject = str(entry.get("subject") or "").strip().upper()
        name = transfer.course_name(entry.get("name"))
        key = transfer.course_key(code)
        if not (code and target and subject and name and key):
            continue
        if key != transfer.course_key(target) or code == target or code in seen_codes:
            continue
        seen_codes.add(code)
        pairs.append((transfer.Section(code, subject, name), target))
    return pairs


def parse_targets(raw_targets: list[dict[str, Any]]) -> list[dict[str, str]]:
    targets: list[dict[str, str]] = []
    for item in raw_targets:
        if not isinstance(item, dict):
            continue
        ma_mon = str(item.get("ma_mon") or "").strip().upper()
        if not ma_mon:
            continue
        targets.append({
            "ma_mon": ma_mon,
            "ma_lop_hp": str(item.get("ma_lop_hp") or "").strip().upper(),
            "ten_mon_full": str(item.get("ten_mon_full") or "").strip(),
        })
    return targets


@dataclass
class SessionState:
    session_id: str
    lock: threading.RLock = field(default_factory=threading.RLock)
    cond: threading.Condition = field(init=False)
    created_at: float = field(default_factory=time.time)
    last_active: float = field(default_factory=time.time)

    # Mode: idle | registering | loading_transfer | transferring | watching
    mode: str = "idle"
    status_text: str = "Đang chờ"
    info_text: str = "Chưa bắt đầu phiên đăng ký"

    targets: list[dict[str, str]] = field(default_factory=list)
    catalog: dict[str, str] = field(default_factory=dict)
    watch_pairs: list[dict[str, str]] = field(default_factory=list)
    watch_status: dict[str, str] = field(default_factory=dict)
    enrolled_snapshot: dict[str, Any] | None = None

    logs: deque[dict[str, Any]] = field(default_factory=lambda: deque(maxlen=MAX_LOG_ITEMS))
    event_seq: int = 0

    stop_event: threading.Event | None = None
    worker_thread: threading.Thread | None = None
    next_retry_at: float | None = None
    retry_reason: str = ""

    def __post_init__(self) -> None:
        self.cond = threading.Condition(self.lock)

    def touch(self) -> None:
        self.last_active = time.time()

    def is_busy(self) -> bool:
        with self.lock:
            return bool(self.worker_thread and self.worker_thread.is_alive())

    def _emit_locked(self) -> None:
        self.event_seq += 1
        self.touch()
        self.cond.notify_all()

    def add_log(self, msg: str, level: str = "info") -> None:
        tag = level.lower()
        if tag == "warning":
            tag = "warn"
        if tag not in ("info", "success", "error", "warn", "request"):
            tag = "info"
        entry = {
            "id": 0,
            "time": datetime.now().strftime("%H:%M:%S"),
            "level": tag,
            "message": str(msg),
        }
        with self.lock:
            entry["id"] = self.event_seq + 1
            self.logs.append(entry)
            self._emit_locked()

    def clear_logs(self) -> None:
        with self.lock:
            self.logs.clear()
            self._emit_locked()

    def set_status(self, mode: str | None = None, status_text: str | None = None, info_text: str | None = None) -> None:
        with self.lock:
            if mode is not None:
                self.mode = mode
            if status_text is not None:
                self.status_text = status_text
            if info_text is not None:
                self.info_text = info_text
            self._emit_locked()

    def snapshot(self) -> dict[str, Any]:
        with self.lock:
            busy = bool(self.worker_thread and self.worker_thread.is_alive())
            retry_in = 0
            if self.next_retry_at is not None:
                remaining = int(round(self.next_retry_at - time.monotonic()))
                if remaining > 0:
                    retry_in = remaining
            return {
                "seq": self.event_seq,
                "mode": self.mode if busy else "idle",
                "busy": busy,
                "status_text": self.status_text if busy else "Đang chờ",
                "info_text": self.info_text,
                "retry_in": retry_in,
                "retry_reason": self.retry_reason if retry_in > 0 else "",
                "targets": [dict(t) for t in self.targets],
                "catalog_count": len(self.catalog),
                "watch_pairs": [dict(p) for p in self.watch_pairs],
                "watch_status": dict(self.watch_status),
                "enrolled_snapshot": self.enrolled_snapshot,
                "logs": list(self.logs),
            }

    def wait_for_update(self, last_seq: int, timeout: float = 20.0) -> tuple[bool, dict[str, Any]]:
        with self.cond:
            if self.event_seq == last_seq:
                self.cond.wait(timeout=timeout)
            changed = self.event_seq != last_seq
        return changed, self.snapshot()

    def request_stop(self) -> bool:
        with self.lock:
            if not (self.worker_thread and self.worker_thread.is_alive()):
                self.mode = "idle"
                self.status_text = "Đang chờ"
                self.next_retry_at = None
                self.retry_reason = ""
                self._emit_locked()
                return False
            if self.stop_event is not None:
                self.stop_event.set()
            self.status_text = "Đang dừng…"
            self.next_retry_at = None
            self.retry_reason = ""
            self._emit_locked()
            return True

    def start_job(self, mode: str, status_text: str, info_text: str, target_fn) -> None:
        with self.lock:
            if self.worker_thread and self.worker_thread.is_alive():
                raise RuntimeError("Phiên này đang có tác vụ chạy. Vui lòng dừng trước khi bắt đầu tác vụ mới.")
            stop = threading.Event()
            self.stop_event = stop
            self.mode = mode
            self.status_text = status_text
            self.info_text = info_text
            self.next_retry_at = None
            self.retry_reason = ""
            self._emit_locked()

            def runner() -> None:
                try:
                    target_fn(stop)
                finally:
                    with self.lock:
                        if self.stop_event is stop:
                            self.mode = "idle"
                            self.status_text = "Đang chờ"
                            self.stop_event = None
                            self.next_retry_at = None
                            self.retry_reason = ""
                            self._emit_locked()

            thread = threading.Thread(target=runner, daemon=True, name=f"ussh-{mode}-{self.session_id[:6]}")
            self.worker_thread = thread
            thread.start()

    def start_registration(self, config: dict[str, Any], raw_targets: list[dict[str, Any]]) -> None:
        targets = parse_targets(raw_targets)
        if not targets:
            raise ValueError("Danh sách học phần đang trống.")
        if not config["COOKIE"]:
            raise ValueError("Thiếu cookie phiên đăng nhập.")
        if not all((config["CONFIG_ID"], config["NAM_HOC"], config["HOC_KY"])):
            raise ValueError("Thiếu mã cấu hình, năm học hoặc học kỳ.")

        config = dict(config)
        config["DELAY"] = max(MIN_REGISTER_DELAY, float(config["DELAY"]))
        with self.lock:
            self.targets = [dict(t) for t in targets]
            for t in self.targets:
                if not t.get("ten_mon_full") and t["ma_mon"] in self.catalog:
                    t["ten_mon_full"] = self.catalog[t["ma_mon"]]

        def job(stop: threading.Event) -> None:
            self.add_log(f"Bắt đầu săn {len(targets)} học phần (nghỉ {config['DELAY']:g}s)…", "info")
            missing_names: set[str] = set()
            backoff = 30.0
            with transfer.session_for(config) as session:
                while not stop.is_set():
                    with self.lock:
                        if not self.targets:
                            break
                        current_targets = list(enumerate(self.targets))

                    try:
                        self.add_log("Đang lấy dữ liệu các lớp…", "request")
                        response = transfer.fetch_data(session, config)
                        json_data, detail = transfer.response_data(response)
                        if not isinstance(json_data, dict):
                            self.add_log(f"Không đọc được JSON từ cổng trường. {detail}", "warn")
                            if stop.wait(config["DELAY"]):
                                break
                            continue

                        backoff = 30.0
                        with self.lock:
                            self.next_retry_at = None
                            self.retry_reason = ""
                            self.catalog.update(transfer.course_catalog(json_data))
                            count_left = len(self.targets)
                            self.info_text = f"{count_left} môn · Cập nhật lúc {datetime.now().strftime('%H:%M:%S')}"
                            self._emit_locked()

                        # Iterate from end to start so removals don't shift earlier indices.
                        for idx, target in reversed(current_targets):
                            if stop.is_set():
                                break
                            subject = target["ma_mon"]
                            name, open_classes = transfer.registration_options(
                                json_data, subject, target.get("ma_lop_hp", "")
                            )
                            if name and name != target.get("ten_mon_full"):
                                with self.lock:
                                    if idx < len(self.targets) and self.targets[idx]["ma_mon"] == subject:
                                        self.targets[idx]["ten_mon_full"] = name
                                        self._emit_locked()
                            if name:
                                missing_names.discard(subject)

                            for cls in open_classes:
                                if stop.is_set():
                                    break
                                code = transfer.section_code(cls)
                                if is_conflict(code, json_data):
                                    self.add_log(f"{code} trùng lịch. Đang tìm lớp khác.", "warn")
                                    continue
                                full_name = (
                                    transfer.course_name(cls.get("tenMonHoc"))
                                    or name
                                    or target.get("ten_mon_full")
                                )
                                if not full_name:
                                    if subject not in missing_names:
                                        self.add_log(
                                            f"{subject} còn chỗ nhưng trường chưa trả tên môn. Sẽ kiểm tra lại ở lượt sau.",
                                            "warn",
                                        )
                                        missing_names.add(subject)
                                    continue
                                if self._fire_registration(session, config, subject, code, full_name):
                                    with self.lock:
                                        if idx < len(self.targets) and self.targets[idx]["ma_mon"] == subject:
                                            self.targets.pop(idx)
                                        self._emit_locked()
                                    break

                    except transfer.Busy as exc:
                        wait = max(config["DELAY"], backoff, exc.retry_after)
                        with self.lock:
                            self.next_retry_at = time.monotonic() + wait
                            self.retry_reason = str(exc)
                            self.info_text = f"Quá tải · Chờ {int(round(wait))}s"
                            self._emit_locked()
                        self.add_log(f"{exc} Chờ {int(round(wait))} giây rồi thử lại.", "warn")
                        if stop.wait(wait):
                            break
                        backoff = min(300.0, backoff * 2)
                        continue
                    except transfer.TransferError as exc:
                        msg = str(exc)
                        self.add_log(msg, "error")
                        lower = msg.lower()
                        if "hết hạn" in lower or "http 401" in lower or "http 403" in lower:
                            self.add_log("Đã tự dừng vì phiên đăng nhập không hợp lệ hoặc hết hạn.", "warn")
                            break
                    except Exception as exc:
                        self.add_log(transfer.error_message(exc), "error")

                    if stop.wait(config["DELAY"]):
                        break

            with self.lock:
                remaining = len(self.targets)
            if remaining == 0:
                self.add_log("ĐÃ SĂN HẾT MÔN! Dừng phiên.", "success")
                self.set_status(info_text="Đã săn hết môn")
            else:
                self.add_log("Đã dừng phiên đăng ký.", "info")
                self.set_status(info_text="Đã dừng phiên đăng ký")

        self.start_job("registering", "Đang đăng ký", f"Khoảng nghỉ {config['DELAY']:g} giây", job)

    def _fire_registration(
        self,
        session: requests.Session,
        config: dict[str, Any],
        subject: str,
        found_class_id: str,
        full_name: str,
    ) -> bool:
        payload = {
            "hocPhan": found_class_id,
            **transfer.course_filters(config, subject, full_name),
            "filter[rotMon]": "5",
        }
        ts = int(time.time() * 1000)
        try:
            self.add_log(f"Đang đăng ký {found_class_id} · {full_name}", "request")
            res = session.post(f"{config['URL_REGISTER']}?t={ts}", data=payload, timeout=10, allow_redirects=False)
            if res.status_code == 200:
                if "maLoaiDky" in res.text:
                    self.add_log(f"ĐĂNG KÝ THÀNH CÔNG: {found_class_id} · {full_name}", "success")
                    return True
                try:
                    msg = transfer.portal_message(res.json())
                except ValueError:
                    msg = transfer.portal_message(res.text[:500])
                self.add_log(f"Server báo: {msg or 'Phản hồi chưa xác nhận đăng ký.'}", "warn")
            elif res.status_code in (429, 503):
                raise transfer.Busy(transfer.retry_seconds(res))
            else:
                _, detail = transfer.response_data(res)
                self.add_log(f"Đăng ký thất bại · {detail}", "error")
        except transfer.Busy:
            raise
        except Exception as exc:
            self.add_log(transfer.error_message(exc), "error")
        return False

    def start_load_enrolled(self, config: dict[str, Any]) -> None:
        if not config["COOKIE"] or not all((config["CONFIG_ID"], config["NAM_HOC"], config["HOC_KY"])):
            raise ValueError("Điền đủ cookie, mã cấu hình, năm học và học kỳ trước khi tải.")

        def report(message: str, wait: float) -> None:
            with self.lock:
                self.next_retry_at = time.monotonic() + wait if wait > 0 else None
                self.retry_reason = message if wait > 0 else ""
                self.info_text = message
                self._emit_locked()
            self.add_log(message + (f" Thử lại sau {int(round(wait))}s." if wait > 0 else ""), "warn" if "quá tải" in message else "info")

        def job(stop: threading.Event) -> None:
            self.add_log("Đang tải danh sách lớp đã đăng ký…", "request")
            try:
                with transfer.session_for(config) as session:
                    data = transfer.load_enrolled(session, config, stop, report)
                if data is None:
                    self.add_log("Đã dừng tải danh sách lớp.", "info")
                    self.set_status(info_text="Đã dừng tải danh sách lớp")
                    return
                snapshot = serialize_transfer_snapshot(data)
                with self.lock:
                    self.enrolled_snapshot = snapshot
                    self.catalog.update(snapshot["catalog"])
                    self.info_text = f"Đã tải {len(snapshot['enrolled'])} lớp · {snapshot['updated_at']}"
                    self._emit_locked()
                self.add_log(f"Đã tải {len(snapshot['enrolled'])} lớp đã đăng ký.", "success")
            except Exception as exc:
                err = transfer.error_message(exc)
                self.add_log(err, "warn")
                self.set_status(info_text="Chưa tải được danh sách lớp")

        self.start_job("loading_transfer", "Đang tải lớp", "Đang tải lớp đã đăng ký…", job)

    def start_single_transfer(
        self,
        config: dict[str, Any],
        source_dict: dict[str, Any],
        target_code: str,
    ) -> None:
        if not config["COOKIE"] or not all((config["CONFIG_ID"], config["NAM_HOC"], config["HOC_KY"])):
            raise ValueError("Điền đủ cookie, mã cấu hình, năm học và học kỳ.")
        source = transfer.Section(
            str(source_dict.get("code") or "").strip().upper(),
            str(source_dict.get("subject") or "").strip().upper(),
            transfer.course_name(source_dict.get("name")),
        )
        target = str(target_code or "").strip().upper()
        if not (source.code and source.subject and source.name and target):
            raise ValueError("Thiếu thông tin lớp nguồn hoặc lớp đích.")

        def job(_stop: threading.Event) -> None:
            pair = f"{source.code} → {target}"
            self.add_log(f"Đang kiểm tra và gửi chuyển {pair}…", "request")
            try:
                with transfer.session_for(config) as session:
                    after = transfer.submit_transfer(session, config, source, target, is_conflict)
                snapshot = serialize_transfer_snapshot(after)
                with self.lock:
                    self.enrolled_snapshot = snapshot
                    self.catalog.update(snapshot["catalog"])
                    self.watch_pairs = [p for p in self.watch_pairs if p["source"] != source.code]
                    self.watch_status.pop(source.code, None)
                    self.info_text = f"Đã chuyển {pair} · {snapshot['updated_at']}"
                    self._emit_locked()
                self.add_log(f"Đã xác minh chuyển từ {source.code} sang {target}.", "success")
            except Exception as exc:
                err = transfer.error_message(exc)
                self.add_log(f"{pair} · {err}", "warn")
                self.set_status(info_text="Chuyển lớp chưa hoàn tất")

        self.start_job("transferring", "Đang chuyển lớp", f"Đang chuyển {source.code} → {target}", job)

    def start_watch_transfers(self, config: dict[str, Any], raw_pairs: list[dict[str, Any]]) -> None:
        pairs = parse_watch_pairs(raw_pairs)
        if not pairs:
            raise ValueError("Danh sách canh chuyển lớp đang trống hoặc không hợp lệ.")
        if not config["COOKIE"] or not all((config["CONFIG_ID"], config["NAM_HOC"], config["HOC_KY"])):
            raise ValueError("Điền đủ cookie, mã cấu hình, năm học và học kỳ.")

        config = dict(config)
        config["DELAY"] = max(MIN_WATCH_DELAY, float(config["DELAY"]))

        with self.lock:
            self.watch_pairs = [
                {"source": src.code, "target": dest, "subject": src.subject, "name": src.name}
                for src, dest in pairs
            ]
            self.watch_status = {src.code: "Đang kiểm tra" for src, _ in pairs}

        def report(message: str, wait: float) -> None:
            with self.lock:
                self.next_retry_at = time.monotonic() + wait if wait > 0 else None
                self.retry_reason = message if wait > 0 else ""
                self.info_text = message
                self._emit_locked()
            if "quá tải" in message or "Mất kết nối" in message:
                self.add_log(message + (f" Thử lại sau {int(round(wait))}s." if wait > 0 else ""), "warn")

        def update(source: transfer.Section, status: str, verified: bool) -> None:
            code = source.code
            with self.lock:
                target = next((p["target"] for p in self.watch_pairs if p["source"] == code), "")
                if verified:
                    self.watch_pairs = [p for p in self.watch_pairs if p["source"] != code]
                    self.watch_status.pop(code, None)
                    self._emit_locked()
                    log_msg = (f"Đã xác minh chuyển từ {code} sang {target}.", "success")
                else:
                    prev = self.watch_status.get(code)
                    self.watch_status[code] = "Xem nhật ký" if "\n" in status else status
                    self._emit_locked()
                    if prev != status and status not in ("Đang chuyển", "Đang xác minh", "Đang chờ chỗ"):
                        log_msg = (f"{code} → {target} · {status}", "warn")
                    else:
                        log_msg = None
            if log_msg:
                self.add_log(*log_msg)

        def job(stop: threading.Event) -> None:
            self.add_log(f"Bắt đầu canh {len(pairs)} cặp chuyển lớp (mỗi {config['DELAY']:g}s)…", "request")
            try:
                with transfer.session_for(config) as session:
                    last_data = transfer.watch_transfers(session, config, pairs, is_conflict, stop, report, update)
                if last_data is not None:
                    try:
                        snapshot = serialize_transfer_snapshot(last_data)
                        with self.lock:
                            self.enrolled_snapshot = snapshot
                            self.catalog.update(snapshot["catalog"])
                            self._emit_locked()
                    except transfer.TransferError:
                        pass
                with self.lock:
                    for p in self.watch_pairs:
                        if self.watch_status.get(p["source"]) in (
                            "Đang chuyển", "Đang xác minh", "Đang chờ chỗ", "Đang kiểm tra", "Vừa hết chỗ"
                        ):
                            self.watch_status[p["source"]] = "Đã dừng"
                    remaining = len(self.watch_pairs)
                    self.info_text = f"Canh chuyển lớp · còn {remaining} mục"
                    self._emit_locked()
                if remaining == 0:
                    self.add_log("Đã hoàn tất toàn bộ danh sách canh chuyển lớp.", "success")
                else:
                    self.add_log(f"Đã dừng canh. Còn {remaining} mục trong danh sách.", "info")
            except Exception as exc:
                err = transfer.error_message(exc)
                self.add_log(err, "warn")
                self.set_status(info_text="Canh chuyển lớp dừng do lỗi")

        self.start_job("watching", "Đang canh", f"Đang canh {len(pairs)} lớp", job)


class SessionManager:
    """In-memory multi-session store with idle eviction."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._sessions: dict[str, SessionState] = {}

    def get(self, session_id: str) -> SessionState:
        cleaned = (session_id or "").strip()
        if not cleaned or len(cleaned) > 128:
            raise ValueError("Thiếu hoặc sai định dạng mã phiên (X-Session-Id).")
        with self._lock:
            self._prune_locked()
            state = self._sessions.get(cleaned)
            if state is None:
                if len(self._sessions) >= MAX_SESSIONS:
                    raise RuntimeError("Server đang đầy phiên hoạt động. Vui lòng thử lại sau ít phút.")
                state = SessionState(session_id=cleaned)
                self._sessions[cleaned] = state
            state.touch()
            return state

    def _prune_locked(self) -> None:
        now = time.time()
        expired = [
            sid for sid, state in self._sessions.items()
            if not state.is_busy() and (now - state.last_active) > SESSION_TTL_SECONDS
        ]
        for sid in expired:
            del self._sessions[sid]


manager = SessionManager()
