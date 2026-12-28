"""Course transfer using the same registration session as the desktop client."""
import ast
import json
import re
import time
from dataclasses import dataclass
from email.utils import parsedate_to_datetime

import requests


class TransferError(Exception):
    """A message that can be displayed without exposing the session or raw response."""


class Busy(TransferError):
    def __init__(self, retry_after=0, *, queued=False):
        message = ("Cổng trường đang quá tải và giới hạn lượt truy cập (queued)."
                   if queued else "Cổng trường đang quá tải.")
        super().__init__(message + " Vui lòng thử lại sau ít phút.")
        self.retry_after = retry_after


class Full(TransferError):
    """The class is eligible but has no seats left."""


def error_message(exc):
    """Show the failure category without echoing headers, cookies or raw exception text."""
    if isinstance(exc, TransferError):
        return str(exc)
    if isinstance(exc, (requests.exceptions.InvalidHeader, UnicodeEncodeError)):
        return "Cookie không đúng định dạng. Kiểm tra ký tự lạ hoặc xuống dòng trong Thiết lập."
    if isinstance(exc, requests.Timeout):
        return "Quá thời gian chờ cổng trường phản hồi. Hãy thử lại sau."
    if isinstance(exc, requests.exceptions.SSLError):
        return "Không xác minh được kết nối HTTPS với cổng trường. Kiểm tra ngày giờ và chứng chỉ."
    if isinstance(exc, requests.exceptions.ProxyError):
        return "Không kết nối được qua proxy. Kiểm tra thiết lập mạng."
    if isinstance(exc, requests.ConnectionError):
        return "Không kết nối được với cổng trường. Kiểm tra mạng rồi thử lại."
    if isinstance(exc, requests.RequestException):
        return f"Lỗi khi nhận phản hồi từ cổng trường ({type(exc).__name__})."
    if isinstance(exc, (ImportError, OSError)):
        return f"Không tải được thành phần ứng dụng ({type(exc).__name__}). Hãy đóng và mở lại tool."
    return f"Không xử lý được dữ liệu ({type(exc).__name__})."


def retry_seconds(response):
    value = response.headers.get("Retry-After")
    if not isinstance(value, str):
        return 0
    try:
        if value.strip().isdigit():
            return int(value)
        return max(0, parsedate_to_datetime(value).timestamp() - time.time())
    except (TypeError, ValueError, OverflowError, OSError):
        return 0


@dataclass(frozen=True)
class Section:
    code: str
    subject: str
    name: str


def session_for(config):
    session = requests.Session()
    session.headers.update({
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
        "Cookie": re.sub(r"^cookie:\s*", "", config["COOKIE"].strip(), flags=re.I),
        "Origin": "https://hcmussh.edu.vn",
        "Referer": "https://hcmussh.edu.vn/user/dang-ky-hoc-phan",
        "X-Requested-With": "XMLHttpRequest",
    })
    return session


def fetch_data(session, config):
    form = {
        "cauHinh[theoKeHoach]": "1",
        "cauHinh[ngoaiKeHoach]": "1",
        "cauHinh[ngoaiCtdt]": "1",
        "cauHinh[chuyenLop]": "1",
        "cauHinh[ghepLop]": "0",
        "cauHinh[ngoaiNgu]": "1",
        "cauHinh[heGhep]": "",
        "cauHinh[isChanHocVuot]": "0",
        "cauHinh[namHoc]": config["NAM_HOC"],
        "cauHinh[hocKy]": config["HOC_KY"],
        "cauHinh[id]": config["CONFIG_ID"],
        "isCheckQueue": "false",
    }
    return session.post(config["URL_GET_DATA"], params={"t": int(time.time() * 1000)},
                        data=form, timeout=10, allow_redirects=False)


def course_name(value):
    """Read a portal translation object, its JSON string, or a name from an older queue."""
    if isinstance(value, str):
        text = value.strip()
        if not text.startswith("{"):
            return text
        try:
            value = json.loads(text)
        except ValueError:
            # Older versions stored str(dict) with single quotes.
            try:
                value = ast.literal_eval(text)
            except (SyntaxError, ValueError):
                return ""
    if isinstance(value, dict):
        for language in ("vi", "en"):
            name = value.get(language)
            if isinstance(name, str) and name.strip():
                return name.strip()
    return ""


def course_filters(config, subject, name):
    return {
        "filter[cauHinh][id]": config["CONFIG_ID"],
        "filter[cauHinh][namHoc]": config["NAM_HOC"],
        "filter[cauHinh][hocKy]": config["HOC_KY"],
        "filter[maMonHoc]": subject,
        "filter[isHocVuot]": "false",
        "filter[loaiMonHoc]": "0",
        "filter[tkbSoLuongDuKienMax]": "200",
        "filter[tenMonHoc]": course_name(name),
        "filter[theoKeHoach]": "true",
    }


def section_code(row):
    return str(row.get("maLopHocPhan") or row.get("maHocPhan") or "").strip().upper()


def course_key(code):
    match = re.fullmatch(r"([A-Z0-9_.-]+)L\d+", code)
    return match[1] if match else None


def _course_rows(node):
    if isinstance(node, dict):
        if node.get("maMonHoc") or node.get("maHocPhan") or node.get("maLopHocPhan"):
            yield node
        for key, value in node.items():
            if key != "listDataTuanHoc" and isinstance(value, (dict, list)):
                yield from _course_rows(value)
    elif isinstance(node, list):
        for child in node:
            yield from _course_rows(child)


def class_records(node):
    for row in _course_rows(node):
        if row.get("maHocPhan") or row.get("maLopHocPhan"):
            yield row


def course_catalog(data):
    """Only keep public course names from the current semester's response."""
    names = {}
    for row in _course_rows(data):
        subject = str(row.get("maMonHoc") or "").strip().upper()
        if subject and subject not in names:
            name = course_name(row.get("tenMonHoc"))
            if name:
                names[subject] = name
    return names


def fetch_catalog(config):
    with session_for(config) as session:
        data, detail = response_data(fetch_data(session, config))
    names = course_catalog(data)
    if not names:
        raise TransferError(f"Không tìm thấy danh mục môn học. {detail}")
    return names


def registration_options(data, subject, requested=""):
    """Read course metadata and seats from one get-data snapshot."""
    name = ""
    choices = {}

    for row in _course_rows(data):
        row_subject = str(row.get("maMonHoc") or "").strip().upper()
        code = section_code(row)
        if row_subject != subject and not (requested and code == requested and not row_subject):
            continue
        # monHocKH can contain the name even when a class row omits it.
        if not name or (requested and code == requested):
            name = course_name(row.get("tenMonHoc")) or name
        if not code or (requested and requested != code):
            continue
        try:
            count = int(row["siSo"])
            limit = int(row["soLuongDuKien"])
        except (KeyError, TypeError, ValueError):
            continue
        if 0 <= count < limit and str(row.get("tinhTrang")) != "3":
            choices.setdefault(code, row)
    return name, list(choices.values())


def registered(data):
    rows = data.get("hocPhanDangKy")
    if not isinstance(rows, list) or any(not isinstance(row, dict) or not section_code(row) for row in rows):
        raise TransferError("Không đọc được kết quả đăng ký. Kiểm tra cookie và đợt đăng ký.")
    sections = {}
    for row in rows:
        code = section_code(row)
        key = course_key(code)
        subject = str(row.get("maMonHoc") or "").strip().upper()
        if not subject and key and key[:4].isdigit():
            subject = key[4:]
        name = course_name(row.get("tenMonHoc"))
        if not name:
            for item in class_records(data):
                if section_code(item) == code or (subject and item.get("maMonHoc") == subject):
                    name = course_name(item.get("tenMonHoc"))
                    if name:
                        break
        sections[code] = Section(code, subject, name)
    return sections


def alternatives(data, source):
    choices = {}
    key = course_key(source.code)
    for row in class_records(data):
        code = section_code(row)
        if not key or code == source.code or course_key(code) != key:
            continue
        if row.get("maMonHoc") and str(row["maMonHoc"]).strip().upper() != source.subject:
            raise TransferError(f"Mã môn của {code} không khớp. Kiểm tra lại trên cổng trường.")
        if code not in choices or "siSo" in row:
            choices[code] = row
    return choices


def validate(data, source, target, *, allow_full=False):
    current = registered(data)
    if current.get(source.code) != source:
        raise TransferError("Lớp đang giữ đã thay đổi. Hãy tải lại danh sách.")
    if not source.name or not source.subject:
        raise TransferError("Thiếu tên hoặc mã môn trong dữ liệu của trường.")
    key = course_key(source.code)
    if not key or key != course_key(target) or not key.endswith(source.subject):
        raise TransferError("Chỉ chuyển giữa hai lớp cùng môn và cùng đợt học.")
    if target in current:
        raise TransferError("Bạn đã đăng ký lớp này.")
    row = alternatives(data, source).get(target)
    if row is None:
        raise TransferError("Không tìm thấy lớp đích trong danh sách của trường.")
    try:
        count, limit = int(row["siSo"]), int(row["soLuongDuKien"])
        if count < 0 or limit <= 0:
            raise ValueError
    except (KeyError, TypeError, ValueError):
        raise TransferError("Chưa xác định được sĩ số lớp đích. Hãy tải lại danh sách.")
    if str(row.get("tinhTrang")) == "3":
        raise TransferError("Lớp đích đang bị khóa.")
    if count >= limit and not allow_full:
        raise Full(f"{target} đã đầy ({count}/{limit}).")
    return count < limit


def portal_message(value, depth=0):
    """Extract a short message without logging the response or session data."""
    if depth > 6:
        return ""
    if isinstance(value, dict):
        for key in ("error", "errors", "errorMessage", "vi", "en", "message", "msg", "warning",
                    "detail", "description", "thongBao", "data", "result"):
            if key in ("data", "result") and not isinstance(value.get(key), dict):
                continue
            if key in value:
                text = portal_message(value[key], depth + 1)
                if text:
                    return text
    elif isinstance(value, list):
        for item in value[:10]:
            text = portal_message(item, depth + 1)
            if text:
                return text
    elif isinstance(value, str):
        text = value.strip()
        if text.startswith(("{", "[")):
            try:
                return portal_message(json.loads(text), depth + 1)
            except ValueError:
                return ""
        if re.search(r"<[^>]+>|cookie|token|authorization|password|sessionid|bearer |https?://|[a-z0-9_-]{32,}", text, re.I):
            return ""
        return " ".join(text.split())[:250]
    return ""


def response_data(response):
    try:
        result = response.json()
    except ValueError:
        result = response.text[:1000]
    message = portal_message(result)
    status = response.status_code
    busy_messages = ("đầy lượt truy cập", "quá tải", "quá nhiều yêu cầu", "too many requests")
    check = result if isinstance(result, str) else message
    queued = isinstance(result, dict) and result.get("queued") is True
    if queued or status in (429, 503) or any(text in check.lower() for text in busy_messages):
        raise Busy(retry_seconds(response), queued=queued)
    if isinstance(result, dict) and isinstance(result.get("error"), dict):
        if result["error"].get("reason") == "end session":
            raise TransferError("Phiên đăng nhập đã hết hạn. Đăng nhập lại và cập nhật cookie trong Thiết lập.")
    if status in (401, 403) or 300 <= status < 400:
        raise TransferError(f"HTTP {status}. {message or 'Kiểm tra phiên đăng nhập và quyền đăng ký.'}")
    if status != 200:
        raise TransferError(f"HTTP {status}. {message or 'Cổng trường không nêu lý do.'}")
    if isinstance(result, str) and result.lstrip().startswith("<"):
        message = "Cổng trường trả về trang HTML. Kiểm tra lại phiên đăng nhập."
    return result, f"HTTP {status} · {message or 'Cổng trường không kèm thông báo.'}"


def read_classes(session, config):
    data, detail = response_data(fetch_data(session, config))
    if not isinstance(data, dict) or "hocPhanDangKy" not in data:
        raise TransferError(f"Không có danh sách lớp đã đăng ký. {detail}")
    return data


def load_enrolled(session, config, stop, report):
    """Retry only a read that the portal explicitly marked busy."""
    delay = 30
    while not stop.is_set():
        try:
            data = read_classes(session, config)
            return None if stop.is_set() else data
        except Busy as exc:
            wait = max(delay, exc.retry_after)
            report("Cổng trường quá tải.", wait)
            if stop.wait(wait):
                return None
            delay = min(300, delay * 2)
            report("Đang tải lại danh sách lớp…", 0)
    return None


def _send(session, config, source, target):
    form = {
        "currHocPhan": source.code,
        "newHocPhan": target,
        **course_filters(config, source.subject, source.name),
    }
    # The portal uses POST for a new registration and PUT for a class change.
    response = session.put(config["URL_REGISTER"], params={"t": int(time.time() * 1000)},
                           data=form, timeout=10, allow_redirects=False)
    _, detail = response_data(response)
    return detail


def unverified(codes, source, target, detail):
    if source.code in codes and target not in codes:
        state = f"Khi kiểm tra lại, bạn vẫn ở {source.code}."
    elif source.code in codes:
        state = "Danh sách đăng ký có cả hai lớp."
    else:
        state = "Danh sách đăng ký không có lớp nào trong hai lớp."
    return f"Chưa xác nhận chuyển lớp. {state}\n{detail}\nTải lại danh sách trước khi gửi lại."


def submit_transfer(session, config, source, target, conflict_check):
    try:
        before = read_classes(session, config)
        validate(before, source, target)
        if conflict_check(target, before, exclude=source.code):
            raise TransferError("Lớp mới trùng lịch với một học phần khác.")
    except TransferError as exc:
        raise TransferError(f"Chưa gửi yêu cầu chuyển. {exc}") from exc
    except requests.RequestException as exc:
        raise TransferError("Chưa gửi yêu cầu chuyển. Không kết nối được khi tải danh sách.") from exc
    try:
        detail = _send(session, config, source, target)
    except TransferError as exc:
        raise TransferError(f"Chưa xác nhận chuyển lớp. {exc} Tải lại danh sách trước khi gửi lại.") from exc
    except requests.RequestException:
        raise TransferError("Mất kết nối khi gửi. Hãy tải lại kết quả trước khi thử lại.")
    try:
        after = read_classes(session, config)
        codes = registered(after)
    except (TransferError, requests.RequestException) as exc:
        reason = str(exc) if isinstance(exc, TransferError) else "Mất kết nối."
        raise TransferError(f"Đã gửi yêu cầu ({detail}). Không xác minh được kết quả. {reason} Tải lại danh sách.") from exc
    if target in codes and source.code not in codes:
        return after
    raise TransferError(unverified(codes, source, target, detail))


def watch_transfers(session, config, pairs, conflict_check, stop, report, update):
    """Use one snapshot for all pairs, then re-read after each attempted swap."""
    interval = max(1.0, config["DELAY"])
    active = dict(pairs)
    pending = None
    backoff = 30
    last_data = None
    while active and (not stop.is_set() or pending is not None):
        try:
            data = read_classes(session, config)
            codes = registered(data)
            last_data = data
            just_checked = None
            if pending is not None:
                source, detail = pending
                target = active[source]
                pending = None
                if source.code in codes and target not in codes:
                    just_checked = source
                    if any(word in detail.lower() for word in
                           ("hết chỗ", "đủ sĩ số", "đầy lớp", "hết slot", "đã đầy", "đã đủ số lượng")):
                        update(source, "Vừa hết chỗ", False)
                    else:
                        update(source, unverified(codes, source, target, detail), False)
                        del active[source]
                elif target not in codes or source.code in codes:
                    update(source, unverified(codes, source, target, detail), False)
                    del active[source]

            for source, target in list(active.items()):
                if target in codes and source.code not in codes:
                    update(source, "Đã chuyển", True)
                    del active[source]

            if stop.is_set():
                break
            for source, target in list(active.items()):
                if source == just_checked:
                    continue
                try:
                    validate(data, source, target)
                    if conflict_check(target, data, exclude=source.code):
                        raise TransferError("Trùng lịch với học phần khác.")
                except Full:
                    update(source, "Đang chờ chỗ", False)
                    continue
                except TransferError as exc:
                    update(source, str(exc), False)
                    del active[source]
                    continue

                update(source, "Đang chuyển", False)
                report(f"{target} còn chỗ. Đang gửi yêu cầu chuyển…", 0)
                if stop.is_set():
                    break
                try:
                    detail = _send(session, config, source, target)
                except Busy:
                    raise
                except TransferError as exc:
                    raise TransferError(f"{source.code} → {target} · Chưa xác nhận chuyển lớp. "
                                        f"{exc} Tải lại danh sách trước khi gửi lại.") from exc
                except requests.RequestException:
                    detail = "Mất kết nối khi gửi. Kiểm tra kết quả trước khi thử lại."
                pending = (source, detail)
                update(source, "Đang xác minh", False)
                report(f"Đang xác minh {target}…", 0)
                # Never use the pre-transfer timetable to decide the next swap.
                break
            if pending is None and active and not stop.is_set():
                backoff = 30
                report(f"Đang canh {len(active)} lớp.", interval)
                if stop.wait(interval):
                    break
        except (Busy, requests.Timeout, requests.ConnectionError) as exc:
            if stop.is_set():
                break
            wait = max(interval, backoff, exc.retry_after if isinstance(exc, Busy) else 0)
            reason = "Cổng trường quá tải." if isinstance(exc, Busy) else "Mất kết nối khi tải dữ liệu."
            report(reason, wait)
            if stop.wait(wait):
                break
            backoff = min(300, backoff * 2)
    return last_data
