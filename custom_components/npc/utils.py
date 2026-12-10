import logging
import sqlite3
import os
from datetime import datetime, timedelta
from typing import Any, Optional
from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)
DB_PATH = "/config/evnvn/evndata.db"


def set_lancapnhapcuoi(hass, userevn, dt=None):
    if dt is None:
        dt = datetime.now()
    if DOMAIN not in hass.data:
        hass.data[DOMAIN] = {}
    if userevn not in hass.data[DOMAIN]:
        hass.data[DOMAIN][userevn] = {}
    hass.data[DOMAIN][userevn]['lancapnhapcuoi'] = dt


def get_lancapnhapcuoi(hass, userevn):
    try:
        return hass.data[DOMAIN][userevn]['lancapnhapcuoi']
    except Exception:
        return None

# Hàm xác định ngày đầu kỳ, cuối kỳ


def tinhngaydauky(ngaydauky: int, today: Optional[datetime] = None):
    if today is None:
        today = datetime.now()
    day = today.day
    month = today.month
    year = today.year

    if ngaydauky == 1:
        start = today.replace(day=1)
    else:
        if day < ngaydauky:
            if month == 1:
                start = today.replace(year=year-1, month=12, day=ngaydauky)
            else:
                start = today.replace(month=month-1, day=ngaydauky)
        else:
            start = today.replace(day=ngaydauky)
    end = today
    if start.month == 12:
        next_month = 1
        next_year = start.year + 1
    else:
        next_month = start.month + 1
        next_year = start.year
    try:
        next_start = start.replace(year=next_year, month=next_month, day=ngaydauky)
    except ValueError:
        last_day_next_month = (start.replace(year=next_year, month=next_month+1, day=1) - timedelta(days=1)).day
        next_start = start.replace(year=next_year, month=next_month, day=last_day_next_month)
    end_ky = next_start - timedelta(days=1)
    prev_end_ky = start - timedelta(days=1)
    return start, end, end_ky, prev_end_ky

# Hàm tính tiền điện bậc thang
# Trả về: tổng tiền đã gồm thuế, dict chi tiết


def tinhtiendien(kwh):
    if kwh is None or kwh <= 0:
        return None, {}
    tiers = [
        {"limit": 50, "price": 1984}, {"limit": 50, "price": 2050}, {"limit": 100, "price": 2380},
        {"limit": 100, "price": 2998}, {"limit": 100, "price": 3350}, {"limit": float("inf"), "price": 3460}
    ]
    total_cost = 0
    remaining_kwh = kwh
    tier_details = []
    for i, tier in enumerate(tiers, 1):
        kwh_in_tier = min(remaining_kwh, tier["limit"])
        cost = kwh_in_tier * tier["price"]
        total_cost += cost
        tier_details.append({f"Bậc thang {i}": {"VNĐ/kWh": tier["price"], "kWh": kwh_in_tier, "Tính Tiền": cost}})
        remaining_kwh -= kwh_in_tier
        if remaining_kwh <= 0:
            break
    tax = total_cost * 0.08
    total_with_tax = total_cost + tax
    return total_with_tax, {"Tiền trước thuế": total_cost, "Thuế 8%": tax, "Chi tiết bậc thang": tier_details}

# Hàm truy vấn dữ liệu từ SQLite


def chuyen_doi_so(value):
    """Chuyển đổi số từ format Việt Nam (dấu phẩy) sang format Python (dấu chấm)"""
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        # Loại bỏ khoảng trắng và chuyển dấu phẩy thành dấu chấm
        value = value.strip().replace(',', '.')
        try:
            return float(value)
        except (ValueError, TypeError):
            return None
    return None


def dinhdangngay(date_str):
    # Chuyển yyyy-mm-dd -> dd-mm-yyyy nếu đúng định dạng
    if isinstance(date_str, str) and len(date_str) == 10 and date_str[4] == "-":
        y, m, d = date_str.split("-")
        return f"{d}-{m}-{y}"
    # Chuyển dd/mm/yyyy -> dd-mm-yyyy nếu đúng định dạng
    if isinstance(date_str, str) and len(date_str) == 10 and date_str[2] == "/" and date_str[5] == "/":
        d, m, y = date_str.split("/")
        return f"{d}-{m}-{y}"
    return date_str


def laychisongay(userevn, date_str):
    date_str = dinhdangngay(date_str)
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute(
        "SELECT chi_so FROM daily_consumption WHERE userevn=? AND ngay=?",
        (userevn, date_str)
    )
    row = cursor.fetchone()
    conn.close()
    _LOGGER.debug(f"laychisongay({userevn}, {date_str}) => {row}")
    if not row or row[0] is None or str(row[0]).strip().lower() == "không có dữ liệu":
        return None
    return chuyen_doi_so(row[0])


def laydientieuthungay(userevn, date_str):
    date_str = dinhdangngay(date_str)
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute(
        "SELECT dien_tieu_thu_kwh FROM daily_consumption WHERE userevn=? AND ngay=?",
        (userevn, date_str)
    )
    row = cursor.fetchone()
    conn.close()
    _LOGGER.debug(f"laydientieuthungay({userevn}, {date_str}) => {row}")
    if not row or row[0] is None or str(row[0]).strip().lower() == "không có dữ liệu":
        return None
    return chuyen_doi_so(row[0])


def laydientieuthuthang(userevn, month, year):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute(
        "SELECT tien_dien, san_luong_kwh FROM monthly_bill WHERE userevn=? AND thang=? AND nam=?",
        (userevn, month, year)
    )
    row = cursor.fetchone()
    conn.close()
    _LOGGER.debug(f"laydientieuthuthang({userevn}, {month}, {year}) => {row}")
    if row:
        return chuyen_doi_so(row[0]), chuyen_doi_so(row[1])
    return None, None


def laychisongaygannhat(userevn, date_str, reverse=False):
    """
    Tra cứu chỉ số đúng ngày được yêu cầu.

    Giữ tham số reverse để tương thích với các nơi gọi cũ, nhưng không dùng
    ngày gần nhất trước/sau: thiếu dữ liệu đúng ngày thì trả về (None, None).
    """
    if not isinstance(date_str, str) or not date_str.strip():
        return None, None

    date_str = date_str.strip()
    try:
        if len(date_str) == 10 and date_str[4] == "-":
            requested_date = datetime.strptime(date_str, "%Y-%m-%d")
        elif len(date_str) == 10 and date_str[2] == "-":
            requested_date = datetime.strptime(date_str, "%d-%m-%Y")
        elif len(date_str) == 10 and date_str[2] == "/":
            requested_date = datetime.strptime(date_str, "%d/%m/%Y")
        else:
            _LOGGER.debug("laychisongaygannhat: Định dạng ngày không hợp lệ: %s", date_str)
            return None, None
    except ValueError:
        _LOGGER.debug("laychisongaygannhat: Ngày không hợp lệ: %s", date_str)
        return None, None

    date_db = requested_date.strftime("%d-%m-%Y")
    conn = None
    try:
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT ngay, chi_so
            FROM daily_consumption
            WHERE userevn = ? AND ngay = ?
              AND chi_so IS NOT NULL
              AND TRIM(CAST(chi_so AS TEXT)) != ''
              AND LOWER(TRIM(CAST(chi_so AS TEXT))) NOT IN
                  ('không có dữ liệu', 'khôngcódữliệu', 'none', 'null')
            LIMIT 1
            """,
            (userevn, date_db),
        )
        row = cursor.fetchone()
        if not row:
            _LOGGER.debug(
                "laychisongaygannhat: Không có dữ liệu đúng ngày %s cho %s; không lấy ngày khác",
                date_db, userevn
            )
            return None, None

        value = chuyen_doi_so(row[1])
        if value is None:
            return None, None
        return value, row[0]
    except Exception as e:
        _LOGGER.debug("laychisongaygannhat: Lỗi truy vấn DB: %s", e)
        return None, None
    finally:
        if conn is not None:
            conn.close()


def laykhoangtieuthukynay(userevn, start_date, end_date):
    start_date = dinhdangngay(start_date)
    end_date = dinhdangngay(end_date)
    from datetime import datetime
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute(
        "SELECT ngay, chi_so, dien_tieu_thu_kwh FROM daily_consumption WHERE userevn=? ORDER BY ngay ASC",
        (userevn,)
    )
    rows = cursor.fetchall()
    conn.close()
    result = []
    try:
        start_dt = datetime.strptime(start_date, "%d-%m-%Y").date()
        end_dt = datetime.strptime(end_date, "%d-%m-%Y").date()
    except Exception:
        _LOGGER.debug(f"laykhoangtieuthukynay: Lỗi chuyển đổi ngày {start_date} hoặc {end_date}")
        return []
    for row in rows:
        try:
            ngay_dt = datetime.strptime(row[0], "%d-%m-%Y").date()
            if start_dt <= ngay_dt <= end_dt:
                result.append(row)
        except Exception:
            continue
    _LOGGER.debug(f"laykhoangtieuthukynay({userevn}, {start_date}, {end_date}) => {result}")
    return result


def layhoadon(userevn, year):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute(
        "SELECT thang, tien_dien, san_luong_kwh FROM monthly_bill WHERE userevn=? AND nam=? ORDER BY thang ASC",
        (userevn, year)
    )
    rows = cursor.fetchall()
    conn.close()
    _LOGGER.debug(f"layhoadon({userevn}, {year}) => {rows}")
    return rows


def laylichcatdien(userevn):
    """Lấy lịch cắt điện từ database"""
    try:
        os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        
        # Create table if not exists
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS power_outage_schedule (
                userevn TEXT,
                ngay_bat_dau TEXT,
                ngay_ket_thuc TEXT,
                thoi_gian_bat_dau TEXT,
                thoi_gian_ket_thuc TEXT,
                ly_do TEXT,
                khu_vuc TEXT,
                PRIMARY KEY (userevn, ngay_bat_dau, thoi_gian_bat_dau)
            )
        """)
        
        cursor.execute(
            """
            SELECT ngay_bat_dau, ngay_ket_thuc, thoi_gian_bat_dau,
                   thoi_gian_ket_thuc, ly_do, khu_vuc
            FROM power_outage_schedule
            WHERE userevn=?
            ORDER BY
                substr(ngay_bat_dau, 7, 4) DESC,
                substr(ngay_bat_dau, 4, 2) DESC,
                substr(ngay_bat_dau, 1, 2) DESC
            """,
            (userevn,)
        )
        rows = cursor.fetchall()
        conn.close()
        _LOGGER.debug(f"laylichcatdien({userevn}) => {rows}")
        result = []
        for row in rows:
            if row[0]:  # ngay_bat_dau
                # Format date if needed
                ngay = str(row[0]) if row[0] else ""
                thoi_gian_tu = str(row[2]) if row[2] else ""
                thoi_gian_den = str(row[3]) if row[3] else ""
                ly_do = str(row[4]) if row[4] else ""
                khu_vuc = str(row[5]) if row[5] else ""
                
                result.append({
                    "Ngày": ngay,
                    "Ngày kết thúc": str(row[1]) if row[1] else ngay,
                    "Thời gian từ": thoi_gian_tu,
                    "Thời gian đến": thoi_gian_den,
                    "Lý do": ly_do,
                    "Khu vực": khu_vuc
                })
        return result
    except Exception as e:
        _LOGGER.debug(f"Error in laylichcatdien: {e}", exc_info=True)
        return []


def lay_tien_no_evn(userevn):
    """Lấy số tiền nợ EVN và ngày cập nhật mới nhất cho userevn từ bảng tien_no_evn."""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute(
        "SELECT tien_no, ngay_cap_nhat FROM tien_no_evn WHERE userevn=? ORDER BY ngay_cap_nhat DESC LIMIT 1",
        (userevn,)
    )
    row = cursor.fetchone()
    conn.close()
    if row:
        return chuyen_doi_so(row[0]), row[1]
    return None, None


def lay_ky_hien_tai(userevn):
    """Lấy dữ liệu tiêu thụ và tiền điện kỳ hiện tại từ database.
    
    Returns:
        tuple: (tieu_thu, tien_dien, ngay_dau_ky, ngay_cap_nhat) hoặc (None, None, None, None)
    """
    try:
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        cursor.execute("""
            SELECT tieu_thu, tien_dien, ngay_dau_ky, ngay_cap_nhat 
            FROM current_period 
            WHERE userevn = ?
        """, (userevn,))
        row = cursor.fetchone()
        conn.close()
        if row:
            return row[0], row[1], row[2], row[3]
        return None, None, None, None
    except Exception as e:
        _LOGGER.debug(f"Error in lay_ky_hien_tai: {e}")
        return None, None, None, None


def luu_ky_hien_tai(userevn, tieu_thu, tien_dien, ngay_dau_ky):
    """Lưu dữ liệu tiêu thụ và tiền điện kỳ hiện tại vào database.
    
    Args:
        userevn: Mã khách hàng
        tieu_thu: Tiêu thụ kỳ này (kWh)
        tien_dien: Tiền điện kỳ này (VND)
        ngay_dau_ky: Ngày đầu kỳ (dd-mm-yyyy)
    """
    try:
        os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        
        # Tạo bảng nếu chưa có
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS current_period (
                userevn TEXT PRIMARY KEY,
                tieu_thu REAL,
                tien_dien INTEGER,
                ngay_dau_ky TEXT,
                ngay_cap_nhat TEXT
            )
        """)
        
        # Lấy dữ liệu hiện tại để tránh ghi đè số 0 vào số đang có
        cursor.execute("SELECT tieu_thu, tien_dien FROM current_period WHERE userevn = ?", (userevn,))
        row = cursor.fetchone()
        
        final_tieu_thu = tieu_thu
        final_tien_dien = tien_dien
        
        if row:
            # Nếu giá trị mới truyền vào là 0 mà trong DB đã có số khác 0, thì giữ lại số cũ
            if tieu_thu <= 0 and row[0] and row[0] > 0:
                final_tieu_thu = row[0]
            if tien_dien <= 0 and row[1] and row[1] > 0:
                final_tien_dien = row[1]
        
        ngay_cap_nhat = datetime.now().strftime("%d-%m-%Y %H:%M:%S")
        cursor.execute("""
            INSERT OR REPLACE INTO current_period 
            (userevn, tieu_thu, tien_dien, ngay_dau_ky, ngay_cap_nhat)
            VALUES (?, ?, ?, ?, ?)
        """, (userevn, final_tieu_thu, final_tien_dien, ngay_dau_ky, ngay_cap_nhat))
        
        conn.commit()
        conn.close()
    except Exception as e:
        _LOGGER.debug(f"Error in luu_ky_hien_tai: {e}")

