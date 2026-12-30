"""Dashboards, notifications, reports, progress and certificates."""
import datetime as dt
import secrets

from .db import insert, one, rows
from .resources import DAYS, list_records, own_ids
from .security import ApiError


def settings(c):
    return {r["key"]: r["value"] for r in rows(c, "SELECT * FROM settings")}


def today():
    return dt.date.today().isoformat()


def eligibility(c, enrollment_id):
    """Certificate requirements for one enrolment."""
    e = one(c, "SELECT e.*, k.course_id, s.full_name, k.name AS class_name, k.name_am AS class_name_am, co.name AS course, co.name_am AS course_am "
               "FROM enrollments e JOIN classes k ON k.id=e.class_id JOIN students s ON s.id=e.student_id JOIN courses co ON co.id=k.course_id WHERE e.id=?", (enrollment_id,))
    if not e:
        raise ApiError("err.not_found", 404)
    cfg = settings(c)
    paid = one(c, "SELECT COALESCE(SUM(amount),0) n FROM payments WHERE enrollment_id=?", (enrollment_id,))["n"]
    att = one(c, "SELECT COUNT(*) total, COALESCE(SUM(status IN('Present','Late')),0) present, COALESCE(SUM(status='Excused'),0) excused FROM attendance WHERE enrollment_id=?", (enrollment_id,))
    counted = att["total"] - att["excused"]
    attendance = round(100 * att["present"] / counted) if counted else 0
    modules = rows(c, "SELECT m.id, m.name, m.name_am, (SELECT score FROM assessments a WHERE a.module_id=m.id AND a.enrollment_id=? "
                      "ORDER BY assessment_date DESC, a.id DESC LIMIT 1) AS score FROM modules m WHERE m.course_id=? ORDER BY sort_order", (enrollment_id, e["course_id"]))
    scores = [m["score"] for m in modules if m["score"] is not None]
    average = round(sum(scores) / len(scores)) if scores else 0
    pass_score, min_att = int(cfg["pass_score"]), int(cfg["min_attendance"])
    checks = {
        "fees": paid + 0.001 >= e["fee"] - e["discount"],
        "attendance": counted > 0 and attendance >= min_att,
        "modules": bool(modules) and len(scores) == len(modules) and all(s >= pass_score for s in scores),
    }
    cert = one(c, "SELECT certificate_no, status FROM certificates WHERE enrollment_id=?", (enrollment_id,))
    return {"enrollment_id": enrollment_id, "student_id": e["student_id"], "student": e["full_name"], "class": e["class_name"], "class_am": e["class_name_am"],
            "course": e["course"], "course_am": e["course_am"], "status": e["status"], "attendance": attendance, "average": average,
            "balance": max(0, e["fee"] - e["discount"] - paid), "modules": modules, "checks": checks, "certificate": cert,
            "eligible": all(checks.values()) and e["status"] != "Dropped" and not cert}


def progress(c, user):
    enrollments = list_records(c, user, "enrollments")
    found = [eligibility(c, e["id"]) for e in enrollments if e["status"] != "Dropped"]
    if user["role"] == "instructor":
        for item in found:
            item["balance"] = None
    return found


def issue_certificate(c, user, enrollment_id):
    if user["role"] not in ("admin", "staff"):
        raise ApiError("err.forbidden", 403)
    info = eligibility(c, enrollment_id)
    if not info["eligible"]:
        raise ApiError("err.not_eligible")
    number = f"GD-{dt.date.today().year}-{secrets.token_hex(4).upper()}"
    insert(c, "certificates", enrollment_id=enrollment_id, certificate_no=number, issue_date=today())
    c.execute("UPDATE enrollments SET status='Completed' WHERE id=?", (enrollment_id,))
    if not one(c, "SELECT 1 x FROM enrollments WHERE student_id=? AND status='Active'", (info["student_id"],)):
        c.execute("UPDATE students SET status='Graduated' WHERE id=?", (info["student_id"],))
    return number


def overdue(c, student_id=None):
    sql = ("SELECT s.full_name AS student, s.phone, k.name AS class, k.name_am AS class_am, e.id, "
           "COALESCE((SELECT SUM(amount) FROM installments i WHERE i.enrollment_id=e.id AND due_date<?),0) - "
           "COALESCE((SELECT SUM(amount) FROM payments p WHERE p.enrollment_id=e.id),0) AS overdue, "
           "e.fee-e.discount-COALESCE((SELECT SUM(amount) FROM payments p WHERE p.enrollment_id=e.id),0) AS balance "
           "FROM enrollments e JOIN students s ON s.id=e.student_id JOIN classes k ON k.id=e.class_id WHERE e.status!='Dropped'")
    args = [today()]
    if student_id is not None:
        sql += " AND s.id=?"
        args.append(student_id)
    return rows(c, sql, args)


def dashboard(c, user):
    role = user["role"]
    day = dt.date.today()
    weekday = DAYS[day.weekday()]
    active = {k["id"] for k in rows(c, "SELECT id FROM classes WHERE start_date<=? AND end_date>=?", (today(), today()))}
    out = {"stats": [], "schedule": [t for t in list_records(c, user, "timetable") if t["weekday"] == weekday and t["class_id"] in active]}

    def stat(key, value, money=False, suffix=""):
        out["stats"].append({"key": key, "value": value, "money": money, "suffix": suffix})

    if role == "student":
        info = progress(c, user)
        live = [p for p in info if p["status"] == "Active"] or info
        stat("stat.attendance", live[0]["attendance"] if live else 0, suffix="%")
        stat("stat.average", live[0]["average"] if live else 0, suffix="%")
        stat("stat.balance", sum(p["balance"] for p in info), True)
        stat("stat.certificates", len([p for p in info if p["certificate"] and p["certificate"]["status"] == "Issued"]))
        out["progress"] = info
        row = one(c, "SELECT status FROM students WHERE id=?", (own_ids(c, user),))
        out["applicant"] = bool(row and row["status"] == "Applicant")
        return out

    students = list_records(c, user, "students")
    attendance = [a for a in list_records(c, user, "attendance") if a["attendance_date"] == today()]
    stat("stat.students", len([s for s in students if s["status"] == "Active"]))
    stat("stat.present", len([a for a in attendance if a["status"] in ("Present", "Late")]))
    if role == "instructor":
        stat("stat.classes", len(list_records(c, user, "classes")))
        stat("stat.assessments", len(list_records(c, user, "assessments")))
    else:
        money = overdue(c)
        month = one(c, "SELECT COALESCE(SUM(amount),0) n FROM payments WHERE payment_date LIKE ?", (today()[:7] + "%",))["n"]
        stat("stat.collected_month", month, True)
        stat("stat.outstanding", sum(max(0, m["balance"]) for m in money), True)
        months = []
        first = day.replace(day=1)
        for _ in range(6):
            total = one(c, "SELECT COALESCE(SUM(amount),0) n FROM payments WHERE payment_date LIKE ?", (first.isoformat()[:7] + "%",))["n"]
            months.insert(0, {"month": first.month, "year": first.year, "total": total})
            first = (first - dt.timedelta(days=1)).replace(day=1)
        out["income"] = months
        out["finance"] = {
            "billed": one(c, "SELECT COALESCE(SUM(fee-discount),0) n FROM enrollments WHERE status!='Dropped'")["n"],
            "collected": one(c, "SELECT COALESCE(SUM(amount),0) n FROM payments")["n"],
            "overdue": sum(max(0, m["overdue"]) for m in money),
            "stock": one(c, "SELECT COALESCE(SUM(quantity*unit_cost),0) n FROM inventory")["n"],
        }
    out["by_course"] = rows(c, "SELECT co.name, co.name_am, COUNT(e.id) AS n FROM courses co LEFT JOIN classes k ON k.course_id=co.id "
                               "LEFT JOIN enrollments e ON e.class_id=k.id AND e.status='Active' "
                               + ("AND k.instructor_id=? " if role == "instructor" else "") + "GROUP BY co.id ORDER BY n DESC",
                           [own_ids(c, user)] if role == "instructor" else [])
    return out


def notifications(c, user):
    role, items = user["role"], []

    def note(key, page, **params):
        items.append({"key": key, "page": page, "params": params})

    if user["temporary"]:
        note("note.temporary", "account")
    for a in rows(c, "SELECT * FROM announcements WHERE audience IN('all',?) OR ?='admin' ORDER BY id DESC LIMIT 5", (role, role)):
        items.append({"key": "note.announcement", "page": "dashboard", "title": a["title"], "title_am": a["title_am"], "body": a["body"], "body_am": a["body_am"], "params": {}})
    if role in ("admin", "staff"):
        n = one(c, "SELECT COUNT(*) n FROM students WHERE status='Applicant'")["n"]
        if n:
            note("note.applicants", "students", count=n)
        for row in overdue(c):
            if row["overdue"] > 0.001:
                note("note.overdue", "installments", name=row["student"], amount=row["overdue"])
        for item in rows(c, "SELECT * FROM inventory WHERE quantity<=reorder_level"):
            note("note.low_stock", "inventory", name=item["item_name"], name_am=item["item_name_am"], count=item["quantity"])
        for p in progress(c, user):
            if p["eligible"]:
                note("note.eligible", "progress", name=p["student"])
    if role == "admin":
        for r in rows(c, "SELECT u.email FROM resets r JOIN users u ON u.id=r.user_id WHERE r.code_hash IS NULL"):
            note("note.reset", "users", email=r["email"])
    if role == "student":
        for row in overdue(c, own_ids(c, user)):
            if row["overdue"] > 0.001:
                note("note.my_overdue", "installments", amount=row["overdue"])
        for p in progress(c, user):
            if p["certificate"] and p["certificate"]["status"] == "Issued":
                note("note.my_certificate", "certificates", number=p["certificate"]["certificate_no"])
    return items


REPORTS = {"payments": ("admin", "staff"), "balances": ("admin", "staff"), "attendance": ("admin", "staff", "instructor"),
           "performance": ("admin", "instructor"), "enrollment": ("admin", "staff"), "stock": ("admin", "staff")}


def report(c, user, name, start, end):
    if name not in REPORTS:
        raise ApiError("err.not_found", 404)
    if user["role"] not in REPORTS[name]:
        raise ApiError("err.forbidden", 403)
    try:
        start = dt.date.fromisoformat(start or "2000-01-01").isoformat()
        end = dt.date.fromisoformat(end or "2999-12-31").isoformat()
    except ValueError:
        raise ApiError("err.invalid", field="date")
    money, between = [], (start, end)
    if name == "payments":
        cols = ["payment_date", "student", "class", "method", "reference", "amount"]
        data = [{"payment_date": p["payment_date"], "student": p["student_label"], "class": p["class_label"], "class_am": p["class_label_am"],
                 "method": p["method"], "reference": p["reference"], "amount": p["amount"]}
                for p in list_records(c, user, "payments") if start <= p["payment_date"] <= end]
        money = ["amount"]
    elif name == "balances":
        cols, money = ["student", "phone", "class", "balance", "overdue"], ["balance", "overdue"]
        data = [{**r, "overdue": max(0, r["overdue"])} for r in overdue(c) if r["balance"] > 0.001]
    elif name == "attendance":
        cols = ["student", "class", "present", "late", "absent", "excused", "rate"]
        groups = {}
        for a in list_records(c, user, "attendance"):
            if start <= a["attendance_date"] <= end:
                g = groups.setdefault(a["enrollment_id"], {"student": a["student_label"], "class": a["class_label"], "class_am": a["class_label_am"],
                                                           "present": 0, "late": 0, "absent": 0, "excused": 0})
                g[a["status"].lower()] += 1
        data = []
        for g in groups.values():
            counted = g["present"] + g["late"] + g["absent"]
            g["rate"] = f"{round(100 * (g['present'] + g['late']) / counted)}%" if counted else "—"
            data.append(g)
    elif name == "performance":
        cols = ["student", "class", "attendance", "average"]
        data = [{"student": p["student"], "class": p["class"], "class_am": p["class_am"], "attendance": f"{p['attendance']}%", "average": p["average"]} for p in progress(c, user)]
    elif name == "enrollment":
        cols, money = ["course", "students", "completed", "billed"], ["billed"]
        data = rows(c, "SELECT co.name AS course, co.name_am AS course_am, COUNT(e.id) AS students, COALESCE(SUM(e.status='Completed'),0) AS completed, "
                       "COALESCE(SUM(e.fee-e.discount),0) AS billed FROM courses co LEFT JOIN classes k ON k.course_id=co.id "
                       "LEFT JOIN enrollments e ON e.class_id=k.id AND e.status!='Dropped' AND e.enrolled_on BETWEEN ? AND ? GROUP BY co.id", between)
    else:
        cols, money = ["item", "category", "quantity", "reorder_level", "value"], ["value"]
        data = rows(c, "SELECT item_name AS item, item_name_am AS item_am, category, quantity, reorder_level, quantity*unit_cost AS value FROM inventory ORDER BY item_name")
    return {"columns": cols, "rows": data, "money": money}
