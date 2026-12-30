"""Every manageable record type: fields, who may do what, and business rules.

The browser builds its tables and forms from this description, and the server
validates against the same description, so the two cannot drift apart.
"""
import datetime as dt
import re

from .db import insert, one, rows, update
from .security import ApiError, check_strength, hash_password

A, I, S, T = "admin", "instructor", "staff", "student"
OFFICE = (A, S)
TEACH = (A, I)
EVERYONE = (A, I, S, T)
DAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")


def F(name, kind="text", required=False, **extra):
    return {"name": name, "type": kind, "required": required, **extra}


def pick(name, options, required=True):
    return F(name, "select", required, options=list(options))


def ref(name, target, required=True):
    return F(name, "ref", required, ref=target)


PERSON = [F("full_name", required=True), F("email", "email"), F("phone", "phone")]
PASSWORD = F("portal_password", "password", virtual=True)
PAID = "COALESCE((SELECT SUM(amount) FROM payments p WHERE p.enrollment_id=e.id),0)"
ENROLLMENT_LABEL = "s.full_name || ' · ' || k.name"
ENROLLMENT_JOIN = "enrollments e JOIN students s ON s.id=e.student_id JOIN classes k ON k.id=e.class_id"


def on_enrollment(alias):
    return (f"SELECT {alias}.*, s.full_name AS student_label, k.name AS class_label, k.name_am AS class_label_am, e.student_id, k.instructor_id "
            f"FROM {alias} JOIN enrollments e ON e.id={alias}.enrollment_id JOIN students s ON s.id=e.student_id JOIN classes k ON k.id=e.class_id")


RESOURCES = {
    "students": {
        "table": "students", "person": T,
        "fields": [F("full_name", required=True), F("email", "email"), F("phone", "phone", True), pick("gender", ["Female", "Male"], False),
                   F("birth_date", "date"), F("address"), F("emergency_contact"), F("skin_notes", "textarea"),
                   ref("interest_course_id", "courses", False), F("enrollment_date", "date"),
                   pick("status", ["Applicant", "Active", "Paused", "Graduated", "Withdrawn"]), PASSWORD],
        "columns": ["full_name", "phone", "interest_course_id", "enrollment_date", "status"],
        "sql": "SELECT students.*, c.name AS interest_course_id_label, c.name_am AS interest_course_id_label_am FROM students LEFT JOIN courses c ON c.id=students.interest_course_id",
        "read": (A, S, I), "create": OFFICE, "update": OFFICE, "delete": (A,),
        "label": "students.full_name",
    },
    "instructors": {
        "table": "instructors", "person": I,
        "fields": [*PERSON, F("specialty"), pick("status", ["Active", "Inactive"]), PASSWORD],
        "columns": ["full_name", "email", "phone", "specialty", "status"],
        "read": OFFICE, "create": (A,), "update": (A,), "delete": (A,), "label": "instructors.full_name",
    },
    "staff": {
        "table": "staff", "person": S,
        "fields": [*PERSON, F("job_title"), pick("status", ["Active", "Inactive"]), PASSWORD],
        "columns": ["full_name", "email", "phone", "job_title", "status"],
        "read": (A,), "create": (A,), "update": (A,), "delete": (A,), "label": "staff.full_name",
    },
    "courses": {
        "table": "courses",
        "fields": [F("name", required=True), F("name_am"), pick("category", ["Makeup", "Hair", "Skincare", "Nails"]),
                   pick("level", ["Beginner", "Intermediate", "Advanced"]), F("weeks", "int", True, min=1, max=104), F("fee", "number", True),
                   F("description", "textarea"), F("description_am", "textarea"), pick("status", ["Active", "Inactive"])],
        "columns": ["name", "category", "level", "weeks", "fee", "status"],
        "read": EVERYONE, "create": (A,), "update": (A,), "delete": (A,), "label": "courses.name",
    },
    "modules": {
        "table": "modules",
        "fields": [ref("course_id", "courses"), F("name", required=True), F("name_am"), F("hours", "int", min=1, max=999), F("sort_order", "int", min=0, max=999)],
        "columns": ["course_id", "name", "hours", "sort_order"],
        "sql": "SELECT modules.*, c.name AS course_id_label, c.name_am AS course_id_label_am FROM modules JOIN courses c ON c.id=modules.course_id",
        "order": "modules.course_id, modules.sort_order",
        "read": EVERYONE, "create": (A,), "update": (A,), "delete": (A,), "label": "c.name || ' · ' || modules.name",
    },
    "classes": {
        "table": "classes",
        "fields": [F("name", required=True), F("name_am"), ref("course_id", "courses"), ref("instructor_id", "instructors"),
                   F("start_date", "date", True), F("end_date", "date", True), F("capacity", "int", True, min=1, max=500), F("room")],
        "columns": ["name", "course_id", "instructor_id", "start_date", "end_date", "enrolled", "room"],
        "sql": "SELECT classes.*, c.name AS course_id_label, c.name_am AS course_id_label_am, i.full_name AS instructor_id_label, "
               "(SELECT COUNT(*) FROM enrollments e WHERE e.class_id=classes.id AND e.status!='Dropped') || ' / ' || capacity AS enrolled "
               "FROM classes JOIN courses c ON c.id=classes.course_id LEFT JOIN instructors i ON i.id=classes.instructor_id",
        "read": (A, S, I), "create": OFFICE, "update": OFFICE, "delete": (A,), "label": "classes.name",
    },
    "timetable": {
        "table": "timetable",
        "fields": [ref("class_id", "classes"), pick("weekday", DAYS), F("start_time", "time", True), F("end_time", "time", True), F("room")],
        "columns": ["class_id", "weekday", "start_time", "end_time", "room"],
        "sql": "SELECT timetable.*, k.name AS class_id_label, k.name_am AS class_id_label_am, i.full_name AS instructor FROM timetable "
               "JOIN classes k ON k.id=timetable.class_id LEFT JOIN instructors i ON i.id=k.instructor_id",
        "order": "CASE weekday WHEN 'Mon' THEN 1 WHEN 'Tue' THEN 2 WHEN 'Wed' THEN 3 WHEN 'Thu' THEN 4 WHEN 'Fri' THEN 5 WHEN 'Sat' THEN 6 ELSE 7 END, start_time",
        "read": EVERYONE, "create": OFFICE, "update": OFFICE, "delete": OFFICE,
    },
    "enrollments": {
        "table": "enrollments",
        "fields": [ref("student_id", "students"), ref("class_id", "classes"), F("enrolled_on", "date", True), F("discount", "number"),
                   F("installment_count", "int", True, virtual=True, create_only=True, min=1, max=12, default=2),
                   pick("status", ["Active", "Completed", "Dropped"])],
        "columns": ["student_id", "class_id", "enrolled_on", "fee", "paid", "balance", "status"],
        "sql": f"SELECT e.*, s.full_name AS student_id_label, k.name AS class_id_label, k.name_am AS class_id_label_am, {PAID} AS paid, "
               f"MAX(0, e.fee-e.discount-{PAID}) AS balance, k.instructor_id FROM {ENROLLMENT_JOIN}",
        "order": "e.id DESC", "id": "e.id",
        "read": (A, S, I, T), "create": OFFICE, "update": OFFICE, "delete": (A,), "label": ENROLLMENT_LABEL,
        "label_from": ENROLLMENT_JOIN, "label_id": "e.id",
    },
    "installments": {
        "table": "installments",
        "fields": [ref("enrollment_id", "enrollments"), F("due_date", "date", True), F("amount", "number", True, positive=True)],
        "columns": ["enrollment_id", "due_date", "amount", "state"],
        "sql": "SELECT installments.*, s.full_name || ' · ' || k.name AS enrollment_id_label, s.full_name || ' · ' || COALESCE(k.name_am,k.name) AS enrollment_id_label_am, e.student_id, k.instructor_id, "
               "CASE WHEN COALESCE((SELECT SUM(amount) FROM payments p WHERE p.enrollment_id=e.id),0) >= "
               "(SELECT SUM(amount) FROM installments x WHERE x.enrollment_id=e.id AND (x.due_date<installments.due_date OR (x.due_date=installments.due_date AND x.id<=installments.id))) "
               "THEN 'Paid' WHEN installments.due_date<date('now','localtime') THEN 'Overdue' ELSE 'Upcoming' END AS state "
               f"FROM installments JOIN enrollments e ON e.id=installments.enrollment_id JOIN students s ON s.id=e.student_id JOIN classes k ON k.id=e.class_id",
        "order": "installments.due_date",
        "read": (A, S, T), "create": OFFICE, "update": OFFICE, "delete": OFFICE,
    },
    "payments": {
        "table": "payments",
        "fields": [ref("enrollment_id", "enrollments"), F("amount", "number", True, positive=True), F("payment_date", "date", True),
                   pick("method", ["Cash", "Telebirr", "CBE Birr", "Bank transfer"]), F("reference"), F("notes", "textarea")],
        "columns": ["enrollment_id", "amount", "payment_date", "method", "reference"],
        "sql": on_enrollment("payments").replace("s.full_name AS student_label", "s.full_name || ' · ' || k.name AS enrollment_id_label, s.full_name || ' · ' || COALESCE(k.name_am,k.name) AS enrollment_id_label_am, s.full_name AS student_label"),
        "order": "payments.payment_date DESC, payments.id DESC",
        "read": (A, S, T), "create": OFFICE, "update": (A,), "delete": (A,),
    },
    "attendance": {
        "table": "attendance",
        "fields": [ref("enrollment_id", "enrollments"), F("attendance_date", "date", True), pick("status", ["Present", "Late", "Absent", "Excused"]), F("notes")],
        "columns": ["enrollment_id", "attendance_date", "status", "notes"],
        "sql": on_enrollment("attendance").replace("s.full_name AS student_label", "s.full_name || ' · ' || k.name AS enrollment_id_label, s.full_name || ' · ' || COALESCE(k.name_am,k.name) AS enrollment_id_label_am, s.full_name AS student_label"),
        "order": "attendance.attendance_date DESC, attendance.id DESC",
        "read": EVERYONE, "create": (A, I, S), "update": (A, I, S), "delete": (A, S),
    },
    "assessments": {
        "table": "assessments",
        "fields": [ref("enrollment_id", "enrollments"), ref("module_id", "modules"), F("assessment_date", "date", True),
                   *[F(n, "int", True, min=0, max=25) for n in ("technique", "hygiene", "creativity", "client_care")], F("feedback", "textarea")],
        "columns": ["enrollment_id", "module_id", "assessment_date", "score", "feedback"],
        "sql": "SELECT assessments.*, s.full_name || ' · ' || k.name AS enrollment_id_label, s.full_name || ' · ' || COALESCE(k.name_am,k.name) AS enrollment_id_label_am, m.name AS module_id_label, m.name_am AS module_id_label_am, "
               "e.student_id, k.instructor_id FROM assessments JOIN enrollments e ON e.id=assessments.enrollment_id JOIN students s ON s.id=e.student_id "
               "JOIN classes k ON k.id=e.class_id JOIN modules m ON m.id=assessments.module_id",
        "order": "assessments.assessment_date DESC, assessments.id DESC",
        "read": (A, I, T), "create": TEACH, "update": TEACH, "delete": TEACH,
    },
    "certificates": {
        "table": "certificates",
        "fields": [F("certificate_no"), F("issue_date", "date", True), pick("status", ["Issued", "Revoked"])],
        "columns": ["certificate_no", "student_label", "course_label", "issue_date", "status"],
        "sql": "SELECT certificates.*, s.full_name AS student_label, c.name AS course_label, c.name_am AS course_label_am, e.student_id, k.instructor_id "
               "FROM certificates JOIN enrollments e ON e.id=certificates.enrollment_id JOIN students s ON s.id=e.student_id "
               "JOIN classes k ON k.id=e.class_id JOIN courses c ON c.id=k.course_id",
        "read": (A, S, T), "create": (), "update": (A,), "delete": (A,),
    },
    "inventory": {
        "table": "inventory",
        "fields": [F("item_name", required=True), F("item_name_am"), pick("category", ["Cosmetics", "Tools", "Hair", "Hygiene", "Equipment"]),
                   F("quantity", "number", True), pick("unit", ["pieces", "sets", "packs", "bottles"]), F("unit_cost", "number"),
                   F("reorder_level", "number"), F("notes", "textarea")],
        "columns": ["item_name", "category", "quantity", "unit", "unit_cost", "reorder_level", "state"],
        "sql": "SELECT inventory.*, CASE WHEN quantity<=reorder_level THEN 'Low' ELSE 'OK' END AS state FROM inventory",
        "read": (A, S, I), "create": OFFICE, "update": OFFICE, "delete": (A,),
    },
    "announcements": {
        "table": "announcements",
        "fields": [F("title", required=True), F("title_am"), F("body", "textarea"), F("body_am", "textarea"), pick("audience", ["all", "instructor", "staff", "student"])],
        "columns": ["title", "audience", "created_on"],
        "read": OFFICE, "create": OFFICE, "update": OFFICE, "delete": OFFICE,
    },
}


def own_ids(c, user):
    row = one(c, "SELECT id FROM students WHERE user_id=?", (user["id"],)) if user["role"] == T else \
        one(c, "SELECT id FROM instructors WHERE user_id=?", (user["id"],))
    return row["id"] if row else -1


def scope(c, user, name):
    """SQL condition limiting students and instructors to their own records."""
    role = user["role"]
    if role == T:
        sid = own_ids(c, user)
        if name in ("enrollments", "installments", "payments", "attendance", "assessments", "certificates"):
            return "e.student_id=?", [sid]
        if name == "timetable":
            return "timetable.class_id IN (SELECT class_id FROM enrollments WHERE student_id=? AND status='Active')", [sid]
    if role == I:
        iid = own_ids(c, user)
        if name in ("enrollments", "attendance", "assessments"):
            return "k.instructor_id=?", [iid]
        if name in ("classes", "timetable"):
            return ("classes" if name == "classes" else "k") + ".instructor_id=?", [iid]
        if name == "students":
            return "students.id IN (SELECT e.student_id FROM enrollments e JOIN classes k ON k.id=e.class_id WHERE k.instructor_id=?)", [iid]
    return "", []


def list_records(c, user, name):
    res = RESOURCES[name]
    where, args = scope(c, user, name)
    sql = res.get("sql", f"SELECT * FROM {res['table']}")
    if where:
        sql += " WHERE " + where
    sql += " ORDER BY " + res.get("order", res["table"] + ".id DESC")
    data = rows(c, sql, args)
    if name == "students" and user["role"] == I:  # teachers need skin notes, not home details
        for row in data:
            for key in ("address", "birth_date", "emergency_contact", "email"):
                row.pop(key, None)
    if name == "enrollments" and user["role"] == I:  # fees are office business
        for row in data:
            for key in ("fee", "discount", "paid", "balance"):
                row.pop(key, None)
    return data


def options(c, user, name):
    res = RESOURCES[name]
    base = res.get("label_from")
    if not base:
        base = res["table"]
        if name == "modules":
            base = "modules JOIN courses c ON c.id=modules.course_id"
    row_id = res.get("label_id", res["table"] + ".id")
    where, args = scope(c, user, name)
    am = ", " + res["table"] + ".name_am AS label_am" if name in ("courses", "classes") else ""
    if name == "modules":
        am = ", COALESCE(c.name_am,c.name) || ' · ' || COALESCE(modules.name_am,modules.name) AS label_am"
    if name == "enrollments":
        am = ", s.full_name || ' · ' || COALESCE(k.name_am,k.name) AS label_am"
    extra = ", modules.course_id AS course_id" if name == "modules" else ""
    if name == "enrollments":
        extra = ", k.course_id AS course_id"
    sql = f"SELECT {row_id} AS id, {res['label']} AS label{am}{extra} FROM {base}" + (" WHERE " + where if where else "") + " ORDER BY label"
    return rows(c, sql, args)


def parse(field, value):
    name, kind = field["name"], field["type"]
    value = "" if value is None else str(value).strip()
    if not value:
        if field["required"]:
            raise ApiError("err.required", field=name)
        if kind in ("number", "int"):
            return 0
        return None
    if len(value) > (2000 if kind == "textarea" else 200):
        raise ApiError("err.too_long", field=name)
    try:
        if kind in ("number", "int"):
            number = float(value)
            low, high = field.get("min", 0), field.get("max", 1e9)
            if not low <= number <= high or (field.get("positive") and number <= 0) or (kind == "int" and not number.is_integer()):
                raise ApiError("err.range", field=name, min=low, max=int(high))
            return int(number) if kind == "int" else round(number, 2)
        if kind == "date":
            return dt.date.fromisoformat(value).isoformat()
        if kind == "time":
            return dt.time.fromisoformat(value).strftime("%H:%M")
        if kind == "ref":
            return int(value)
    except ValueError:
        raise ApiError("err.invalid", field=name)
    if kind == "email":
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", value):
            raise ApiError("err.email", field=name)
        return value.lower()
    if kind == "phone" and not re.fullmatch(r"\+?[0-9 ()-]{7,20}", value):
        raise ApiError("err.phone", field=name)
    if kind == "select" and value not in field["options"]:
        raise ApiError("err.invalid", field=name)
    return value


def balance_of(c, enrollment_id, ignore_payment=0):
    e = one(c, "SELECT fee-discount AS net FROM enrollments WHERE id=?", (enrollment_id,))
    if not e:
        raise ApiError("err.not_found", 404)
    paid = one(c, "SELECT COALESCE(SUM(amount),0) AS n FROM payments WHERE enrollment_id=? AND id!=?", (enrollment_id, ignore_payment))["n"]
    return round(e["net"] - paid, 2)


def check_rules(c, user, name, v, row_id):
    """Rules that involve more than one field or table."""
    old = one(c, f"SELECT * FROM {RESOURCES[name]['table']} WHERE id=?", (row_id,)) if row_id else None
    if name == "classes":
        if v["end_date"] < v["start_date"]:
            raise ApiError("err.date_order")
        if row_id and v["capacity"] < one(c, "SELECT COUNT(*) n FROM enrollments WHERE class_id=? AND status!='Dropped'", (row_id,))["n"]:
            raise ApiError("err.class_full")
    if name == "timetable":
        if v["end_time"] <= v["start_time"]:
            raise ApiError("err.time_order")
        k = one(c, "SELECT * FROM classes WHERE id=?", (v["class_id"],))
        if not k:
            raise ApiError("err.invalid", field="class_id")
        room = v["room"] or k["room"]
        clash = one(c, "SELECT t.id FROM timetable t JOIN classes o ON o.id=t.class_id WHERE t.id!=? AND t.weekday=? AND t.start_time<? AND t.end_time>? "
                       "AND o.start_date<=? AND o.end_date>=? AND (o.id=? OR o.instructor_id=? OR (? IS NOT NULL AND lower(COALESCE(t.room,o.room))=lower(?)))",
                    (row_id or 0, v["weekday"], v["end_time"], v["start_time"], k["end_date"], k["start_date"], k["id"], k["instructor_id"], room, room))
        if clash:
            raise ApiError("err.clash", 409)
    if name == "enrollments":
        k = one(c, "SELECT k.*, c.fee AS course_fee FROM classes k JOIN courses c ON c.id=k.course_id WHERE k.id=?", (v["class_id"],))
        if not k:
            raise ApiError("err.invalid", field="class_id")
        if old and (old["class_id"] != v["class_id"] or old["student_id"] != v["student_id"]):
            raise ApiError("err.enrollment_locked")
        if not old:
            v["fee"] = k["course_fee"]
        taken = one(c, "SELECT COUNT(*) n FROM enrollments WHERE class_id=? AND status!='Dropped' AND id!=?", (k["id"], row_id or 0))["n"]
        if v["status"] != "Dropped" and taken >= k["capacity"]:
            raise ApiError("err.class_full")
        net = (old or v)["fee"] - v["discount"]
        paid = one(c, "SELECT COALESCE(SUM(amount),0) n FROM payments WHERE enrollment_id=?", (row_id or 0,))["n"]
        if net < 0 or net < paid:
            raise ApiError("err.discount")
    if name == "payments":
        if v["amount"] > balance_of(c, v["enrollment_id"], row_id or 0) + 0.001:
            raise ApiError("err.overpay")
    if name == "installments":
        planned = one(c, "SELECT COALESCE(SUM(amount),0) n FROM installments WHERE enrollment_id=? AND id!=?", (v["enrollment_id"], row_id or 0))["n"]
        e = one(c, "SELECT fee-discount AS net FROM enrollments WHERE id=?", (v["enrollment_id"],))
        if not e or planned + v["amount"] > e["net"] + 0.001:
            raise ApiError("err.plan_exceeds")
    if name in ("attendance", "assessments"):
        e = one(c, "SELECT k.instructor_id, k.course_id FROM enrollments e JOIN classes k ON k.id=e.class_id WHERE e.id=?", (v["enrollment_id"],))
        if not e:
            raise ApiError("err.invalid", field="enrollment_id")
        if user["role"] == I and e["instructor_id"] != own_ids(c, user):
            raise ApiError("err.forbidden", 403)
        if name == "attendance" and v["attendance_date"] > dt.date.today().isoformat():
            raise ApiError("err.future_date")
        if name == "assessments":
            if not one(c, "SELECT 1 x FROM modules WHERE id=? AND course_id=?", (v["module_id"], e["course_id"])):
                raise ApiError("err.module_course")
            v["score"] = v["technique"] + v["hygiene"] + v["creativity"] + v["client_care"]


def installment_plan(c, enrollment_id, net, start, count):
    cents = round(net * 100)
    if cents <= 0:
        return
    first = dt.date.fromisoformat(start)
    for n in range(count):
        part = cents // count + (cents % count if n == 0 else 0)
        insert(c, "installments", enrollment_id=enrollment_id, due_date=(first + dt.timedelta(days=30 * n)).isoformat(), amount=part / 100)


def sync_account(c, res, row_id, values, password):
    """Create or update the portal login that belongs to a person record."""
    row = one(c, f"SELECT * FROM {res['table']} WHERE id=?", (row_id,))
    active = 0 if row["status"] in ("Inactive", "Withdrawn") else 1
    if row["user_id"]:
        account = {"name": row["full_name"], "active": active}
        if row["email"]:
            account["email"] = row["email"]
        if password:
            check_strength(password)
            account["password"] = hash_password(password)
            c.execute("DELETE FROM sessions WHERE user_id=?", (row["user_id"],))
        update(c, "users", row["user_id"], **account)
        if not active:
            c.execute("DELETE FROM sessions WHERE user_id=?", (row["user_id"],))
    elif password:
        check_strength(password)
        if not row["email"]:
            raise ApiError("err.email_needed")
        if one(c, "SELECT 1 x FROM users WHERE email=?", (row["email"],)):
            raise ApiError("err.email_taken", 409)
        user_id = insert(c, "users", name=row["full_name"], email=row["email"], password=hash_password(password), role=res["person"], active=active)
        update(c, res["table"], row_id, user_id=user_id)


def save(c, user, name, body, row_id=None):
    res = RESOURCES[name]
    if user["role"] not in res["update" if row_id else "create"]:
        raise ApiError("err.forbidden", 403)
    if row_id:
        current = next((r for r in list_records(c, user, name) if r["id"] == row_id), None)
        if not current:
            raise ApiError("err.not_found", 404)
    values, extra = {}, {}
    for field in res["fields"]:
        if field.get("create_only") and row_id:
            continue
        if field["type"] == "password":
            extra[field["name"]] = str(body.get(field["name"]) or "")
            continue
        parsed = parse(field, body.get(field["name"]))
        (extra if field.get("virtual") else values)[field["name"]] = parsed
    if name == "certificates":
        values.pop("certificate_no")
    check_rules(c, user, name, values, row_id)
    if row_id:
        before = one(c, f"SELECT * FROM {res['table']} WHERE id=?", (row_id,))
        update(c, res["table"], row_id, **values)
        if name == "enrollments" and before["discount"] != values["discount"]:
            count = one(c, "SELECT COUNT(*) n FROM installments WHERE enrollment_id=?", (row_id,))["n"] or 1
            c.execute("DELETE FROM installments WHERE enrollment_id=?", (row_id,))
            installment_plan(c, row_id, before["fee"] - values["discount"], values["enrolled_on"], count)
    else:
        row_id = insert(c, res["table"], **values)
        if name == "enrollments":
            installment_plan(c, row_id, values["fee"] - values["discount"], values["enrolled_on"], extra["installment_count"])
            c.execute("UPDATE students SET status='Active', enrollment_date=COALESCE(enrollment_date,?) WHERE id=? AND status IN('Applicant','Graduated')",
                      (values["enrolled_on"], values["student_id"]))
    if res.get("person"):
        sync_account(c, res, row_id, values, extra.get("portal_password"))
    return row_id


def remove(c, user, name, row_id):
    res = RESOURCES[name]
    if user["role"] not in res["delete"]:
        raise ApiError("err.forbidden", 403)
    if not any(r["id"] == row_id for r in list_records(c, user, name)):
        raise ApiError("err.not_found", 404)
    person = one(c, f"SELECT user_id FROM {res['table']} WHERE id=?", (row_id,)) if res.get("person") else None
    c.execute(f"DELETE FROM {res['table']} WHERE id=?", (row_id,))
    if person and person["user_id"]:
        c.execute("DELETE FROM users WHERE id=?", (person["user_id"],))
