"""Sample data. All people, phone numbers and amounts are invented."""
import datetime as dt
import os

from .db import connect, insert
from .resources import installment_plan
from .security import hash_password

ADMIN_EMAIL, ADMIN_PASSWORD = "admin@glowdesk.local", "GlowDesk2026!"
DEMO_ACCOUNTS = {"instructor": "sara@glowdesk.local", "staff": "staff@glowdesk.local", "student": "maya@example.com"}
DEMO_PASSWORD = "Demo2026!"


def seed(force=False):
    with connect() as c:
        if c.execute("SELECT 1 FROM users").fetchone() and not force:
            return False
        t = dt.date.today()
        day = lambda n: (t + dt.timedelta(days=n)).isoformat()
        for key, value in {"school": "GlowDesk Makeup Academy", "school_am": "ግሎውዴስክ የሜካፕ አካዳሚ", "city": "Addis Ababa", "city_am": "አዲስ አበባ",
                           "phone": "+251 911 000 000", "min_attendance": "75", "pass_score": "60"}.items():
            insert(c, "settings", key=key, value=value)

        def account(name, email, role, password=DEMO_PASSWORD, temporary=0):
            return insert(c, "users", name=name, email=email, password=hash_password(password), role=role, temporary=temporary)

        account("Academy Administrator", ADMIN_EMAIL, "admin", ADMIN_PASSWORD, 1)
        if os.environ.get("SEED_SAMPLE", "true").lower() == "false":  # empty academy: administrator only
            return True

        sara = insert(c, "instructors", user_id=account("Sara Alemu", DEMO_ACCOUNTS["instructor"], "instructor"), full_name="Sara Alemu",
                      email=DEMO_ACCOUNTS["instructor"], phone="+251 911 100 001", specialty="Bridal & editorial makeup")
        liya = insert(c, "instructors", full_name="Liya Girma", email="liya@glowdesk.local", phone="+251 911 100 002", specialty="Hair styling & braiding")
        insert(c, "staff", user_id=account("Selam Desta", DEMO_ACCOUNTS["staff"], "staff"), full_name="Selam Desta",
               email=DEMO_ACCOUNTS["staff"], phone="+251 911 200 001", job_title="Registrar")

        catalogue = [
            ("Professional Makeup Artistry", "ሙያዊ የሜካፕ ጥበብ", "Makeup", "Advanced", 12, 18000,
             "Foundations, complexion, colour theory and editorial looks.", "መሠረታዊ ትምህርት፣ የፊት ቆዳ ዝግጅት፣ የቀለም ንድፈ ሐሳብ እና የመጽሔት ሜካፕ።",
             [("Skin preparation and hygiene", "የቆዳ ዝግጅትና ንጽሕና"), ("Colour theory and complexion", "የቀለም ንድፈ ሐሳብ"), ("Editorial looks", "የመጽሔት ሜካፕ")]),
            ("Bridal Makeup Masterclass", "የሙሽራ ሜካፕ ልዩ ሥልጠና", "Makeup", "Intermediate", 6, 12000,
             "Bridal consultation, long-wear looks and a practical portfolio.", "የሙሽራ ምክክር፣ ረጅም ሰዓት የሚቆይ ሜካፕ እና የሥራ ማሳያ።",
             [("Client consultation", "የደንበኛ ምክክር"), ("Long-wear bridal look", "ረጅም ሰዓት የሚቆይ የሙሽራ ሜካፕ")]),
            ("Hair Styling and Braiding", "የፀጉር አሠራርና ሹሩባ", "Hair", "Beginner", 10, 15000,
             "Washing, blow-drying, braids, updos and salon hygiene.", "ፀጉር ማጠብ፣ ማድረቅ፣ ሹሩባ፣ የተለያዩ አሠራሮች እና የሳሎን ንጽሕና።",
             [("Washing and blow-drying", "ማጠብና ማድረቅ"), ("Braiding techniques", "የሹሩባ ዘዴዎች")]),
        ]
        courses, modules = [], []
        for name, am, cat, level, weeks, fee, desc, desc_am, mods in catalogue:
            cid = insert(c, "courses", name=name, name_am=am, category=cat, level=level, weeks=weeks, fee=fee, description=desc, description_am=desc_am)
            courses.append((cid, fee))
            modules.append([insert(c, "modules", course_id=cid, name=m, name_am=ma, hours=12, sort_order=n + 1) for n, (m, ma) in enumerate(mods)])

        classes = []
        for n, (name, am, teacher, start, end, room, slots) in enumerate([
            ("Weekend Glam Cohort", "የቅዳሜና እሑድ ሜካፕ ክፍል", sara, -45, 40, "Studio A", [("Sat", "09:00", "13:00"), ("Sun", "09:00", "13:00")]),
            ("Bridal Evening Group", "የማታ የሙሽራ ሜካፕ ክፍል", sara, -30, 14, "Studio B", [("Tue", "17:30", "20:00"), ("Thu", "17:30", "20:00")]),
            ("Morning Hair Class", "የጠዋት የፀጉር ክፍል", liya, -20, 50, "Salon", [("Mon", "08:30", "11:30"), ("Wed", "08:30", "11:30"), ("Fri", "08:30", "11:30")]),
        ]):
            kid = insert(c, "classes", name=name, name_am=am, course_id=courses[n][0], instructor_id=teacher, start_date=day(start), end_date=day(end), capacity=16, room=room)
            classes.append(kid)
            for weekday, begin, finish in slots:
                insert(c, "timetable", class_id=kid, weekday=weekday, start_time=begin, end_time=finish, room=room)

        names = ["Maya Bekele", "Hana Tesfaye", "Bethel Mekonnen", "Eden Haile", "Ruth Assefa", "Mahlet Tadesse", "Sofia Ahmed", "Kalkidan Worku", "Yordanos Kebede"]
        for i, name in enumerate(names):
            n = i % 3
            email = DEMO_ACCOUNTS["student"] if i == 0 else f"student{i + 1}@example.com"
            user_id = account(name, email, "student") if i == 0 else None
            sid = insert(c, "students", user_id=user_id, full_name=name, email=email, phone=f"+251 911 000 {i + 1:03d}", gender="Female",
                         enrollment_date=day(-45 + i * 3), status="Active")
            enrolled = day(-45 + i * 3)
            eid = insert(c, "enrollments", student_id=sid, class_id=classes[n], enrolled_on=enrolled, fee=courses[n][1], discount=0)
            installment_plan(c, eid, courses[n][1], enrolled, 3)
            share = [1, 2 / 3, 1 / 3][i % 3]
            insert(c, "payments", enrollment_id=eid, amount=round(courses[n][1] * share), payment_date=day(-((i * 17) % 75)),
                   method=["Telebirr", "Cash", "Bank transfer", "CBE Birr"][i % 4], reference=f"SAMPLE-{i + 1:03d}")
            for d in range(1, 9):
                status = "Absent" if (i + d) % 9 == 0 else "Late" if (i + d) % 7 == 0 else "Present"
                insert(c, "attendance", enrollment_id=eid, attendance_date=day(-d * 3), status=status)
            graded = modules[n] if i % 3 != 2 else modules[n][:1]
            for m, mid in enumerate(graded):
                marks = [17 + (i + m) % 8, 20 + i % 5, 15 + (i + 2 * m) % 9, 18 + (i + m) % 6]
                insert(c, "assessments", enrollment_id=eid, module_id=mid, assessment_date=day(-20 + m * 6), technique=marks[0], hygiene=marks[1],
                       creativity=marks[2], client_care=marks[3], score=sum(marks), feedback="")
        insert(c, "students", full_name="Tigist Abebe", email="applicant@example.com", phone="+251 911 000 050", interest_course_id=courses[1][0], status="Applicant")

        for name, am, cat, qty, unit, cost, level in [
            ("Foundation palette", "የፋውንዴሽን ቀለም ስብስብ", "Cosmetics", 12, "sets", 1800, 4), ("Brush set", "የሜካፕ ብሩሽ ስብስብ", "Tools", 9, "sets", 2500, 4),
            ("False lashes", "ሰው ሠራሽ የዓይን ሽፋሽፍት", "Cosmetics", 3, "packs", 120, 10), ("Hair extensions", "የፀጉር ማስረዘሚያ", "Hair", 22, "packs", 600, 8),
            ("Disinfectant spray", "የጀርም ማጥፊያ ርጭት", "Hygiene", 2, "bottles", 350, 5), ("Ring light", "የቀለበት መብራት", "Equipment", 6, "pieces", 3200, 2)]:
            insert(c, "inventory", item_name=name, item_name_am=am, category=cat, quantity=qty, unit=unit, unit_cost=cost, reorder_level=level)
        insert(c, "announcements", title="Welcome to the new term", title_am="እንኳን ወደ አዲሱ የትምህርት ዘመን በደህና መጡ",
               body="Please bring your brush kit to every practical class.", body_am="እባክዎ በእያንዳንዱ የተግባር ክፍል የብሩሽ ስብስብዎን ይዘው ይምጡ።", audience="all")
    return True
