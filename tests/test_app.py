#!/usr/bin/env python3
"""가족 시간표(배포용) 자동 검증 — Playwright 데스크톱·모바일.

- 로컬 HTTP 서버(work/family-timetable)에서 앱을 띄우고
- 구성원 추가·이름/색상 변경·삭제, 일정 추가·편집(이름 일괄 변경),
- 길게 눌러 드래그 이동 + 겹침 시 밀려남 + 흔들림 효과,
- JSON 파일 내보내기 / 공유 코드 / JSON 파일 불러오기,
- 선택형 클라우드 동기화(Apps Script 모의 서버) 동작,
- 모바일 레이아웃과 터치 드래그를 확인한다.
"""
import json
import os
import sys
import threading
import time
import base64
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from urllib.parse import urlparse, parse_qs

from playwright.sync_api import sync_playwright

HERE = os.path.dirname(os.path.abspath(__file__))
APP_DIR = os.path.dirname(HERE)
SHOTS = os.path.join(HERE, "shots")
PORT = 8791
BASE = f"http://127.0.0.1:{PORT}/index.html"
CLOUD_URL = "https://script.google.com/macros/s/MOCK_FAMILY_TIMETABLE/exec"

results = []


def check(name, cond, detail=""):
    line = ("PASS  " if cond else "FAIL  ") + name + ("" if cond else "  :: " + str(detail)[:600])
    results.append((bool(cond), name, detail))
    print(line, flush=True)
    return bool(cond)


class QuietHandler(SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw):
        super().__init__(*a, directory=APP_DIR, **kw)

    def log_message(self, *a):
        pass

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()


def start_server():
    srv = ThreadingHTTPServer(("127.0.0.1", PORT), QuietHandler)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    return srv


def app_state(page):
    return page.evaluate("JSON.parse(localStorage.getItem('FAMILY_TIMETABLE_V1'))")


def rect_of(page, selector):
    return page.evaluate(
        """(sel) => { const el = document.querySelector(sel); if (!el) return null;
        const r = el.getBoundingClientRect(); return {x:r.x, y:r.y, w:r.width, h:r.height, left:r.left, right:r.right, top:r.top, bottom:r.bottom}; }""",
        selector,
    )


def member_id(state, name):
    for m in state["members"]:
        if m["name"] == name:
            return m["id"]
    return None


def find_block(page, member, day, subject=None, start=None):
    """해당 구성원 카드에서 조건에 맞는 블록의 선택자·상태를 찾는다."""
    return page.evaluate(
        """({name, day, subject, start}) => {
            const card = [...document.querySelectorAll('.timetable-card')].find(c => c.dataset.memberName === name);
            if (!card) return null;
            const blocks = [...card.querySelectorAll('.day-track[data-day="' + day + '"] .schedule-block')];
            for (const b of blocks) {
                const subj = b.querySelector('.block-subject').textContent;
                const time = b.querySelector('.block-time').textContent;
                if (subject !== null && subj !== subject) continue;
                if (start !== null && !time.startsWith(start + '~')) continue;
                const r = b.getBoundingClientRect();
                return {id: b.dataset.id, subject: subj, time: time, x: r.x, y: r.y, w: r.width, h: r.height};
            }
            return null;
        }""",
        {"name": member, "day": day, "subject": subject, "start": start},
    )


def track_point(page, member, day, start_time, grab_off_y):
    """카드 안 day-track에서 시작 시각 start_time 위치의 포인터 좌표(트랙 가운데 X)."""
    return page.evaluate(
        """({name, day, startTime, grabOffY}) => {
            const card = [...document.querySelectorAll('.timetable-card')].find(c => c.dataset.memberName === name);
            if (!card) return null;
            const track = card.querySelector('.day-track[data-day="' + day + '"]');
            const r = track.getBoundingClientRect();
            const g = JSON.parse(localStorage.getItem('FAMILY_TIMETABLE_V1')).grid;
            const ppm = window.innerWidth <= 768 ? 1.75 : 2.0;
            const [h, m] = startTime.split(':').map(Number);
            const y = r.top + (h * 60 + m - g.startMin) * ppm + grabOffY;
            return {x: r.left + r.width / 2, y: y, trackTop: r.top};
        }""",
        {"name": member, "day": day, "startTime": start_time, "grabOffY": grab_off_y},
    )


# ============================================================================
# 1) 데스크톱
# ============================================================================
def run_desktop(browser):
    ctx = browser.new_context(viewport={"width": 1200, "height": 950})
    page = ctx.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("dialog", lambda d: d.accept())

    page.goto(BASE, wait_until="domcontentloaded")
    page.wait_for_selector(".timetable-card", timeout=8000)

    title = page.locator("#familyTitle").inner_text()
    check("desktop: first run shows family title", title == "우리 가족 시간표", title)
    check("desktop: first run has 2 sample member cards", page.locator(".timetable-card").count() == 2,
          page.locator(".timetable-card").count())
    check("desktop: sample has 13 blocks", page.locator(".schedule-block").count() == 13,
          page.locator(".schedule-block").count())
    check("desktop: badge shows local save", page.locator("#syncBadge").inner_text() == "이 기기에 저장",
          page.locator("#syncBadge").inner_text())
    tab_texts = page.locator("#tabs .tab").all_inner_texts()
    check("desktop: tabs are 전체/첫째/둘째/학원비", tab_texts == ["전체", "첫째 시간표", "둘째 시간표", "💰 학원비"], tab_texts)
    check("desktop: no page errors on load", not errors, errors)
    os.makedirs(SHOTS, exist_ok=True)
    page.screenshot(path=os.path.join(SHOTS, "desktop_01_initial.png"))

    # ---------- 설정: 가족 이름 / 구성원 이름·색상 변경 / 추가 ----------
    page.click("#settingsBtn")
    page.wait_for_selector("#settingsModal.open")
    page.fill("#familyNameInput", "김가족 시간표")
    row0 = page.locator("#memberEditList .member-row").nth(0)
    row0.locator(".m-name").fill("큰아이")
    row0.locator(".m-color").select_option("emerald")
    page.click("#addMemberBtn")
    page.wait_for_timeout(100)
    rows = page.locator("#memberEditList .member-row")
    check("desktop: add member row appears", rows.count() == 3, rows.count())
    rows.nth(2).locator(".m-name").fill("셋째")
    rows.nth(2).locator(".m-color").select_option("amber")
    page.click("#settingsSaveBtn")
    page.wait_for_timeout(200)
    st = app_state(page)
    check("desktop: family name saved", page.locator("#familyTitle").inner_text() == "김가족 시간표")
    check("desktop: member renamed + colored + added",
          [m["name"] for m in st["members"]] == ["큰아이", "둘째", "셋째"] and st["members"][0]["color"] == "emerald" and st["members"][2]["color"] == "amber",
          st["members"])
    check("desktop: 3 member cards rendered", page.locator(".timetable-card").count() == 3,
          page.locator(".timetable-card").count())
    check("desktop: card uses member theme color",
          page.evaluate("getComputedStyle(document.querySelector('.timetable-card[data-member-name=\"큰아이\"]')).getPropertyValue('--m-main').trim()") == "#10b981")
    page.click("#settingsCloseBtn")

    # ---------- 일정 추가 (셋째 탭에서) ----------
    st = app_state(page)
    shet_id = member_id(st, "셋째")
    page.click(f'#tabs .tab[data-filter="{shet_id}"]')
    page.wait_for_timeout(100)
    page.click("#topAddBtn")
    page.wait_for_selector("#editModal.open")
    check("desktop: add modal preselects current member", page.locator("#nameInput").input_value() == shet_id)
    page.select_option("#dayInput", "수요일")
    page.fill("#startInput", "15:00")
    page.fill("#endInput", "16:00")
    page.fill("#subjectInput", "수영")
    page.click("#editSaveBtn")
    page.wait_for_timeout(200)
    st = app_state(page)
    sched_shet = [s for s in st["schedules"] if s["memberId"] == shet_id]
    check("desktop: schedule added for new member",
          len(sched_shet) == 1 and sched_shet[0]["subject"] == "수영" and sched_shet[0]["day"] == "수요일" and sched_shet[0]["startTime"] == "15:00",
          sched_shet)
    check("desktop: new block shown on board",
          find_block(page, "셋째", "수요일", "수영", "15:00") is not None)

    # ---------- 구성원 삭제 시 그 구성원 일정도 정리 ----------
    page.click("#settingsBtn")
    page.wait_for_selector("#settingsModal.open")
    page.locator("#memberEditList .member-row").nth(2).locator(".m-del").click()  # confirm 자동 수락
    page.wait_for_timeout(100)
    page.click("#settingsSaveBtn")
    page.wait_for_timeout(200)
    st = app_state(page)
    check("desktop: member deleted and their schedules cleaned",
          [m["name"] for m in st["members"]] == ["큰아이", "둘째"] and all(s["memberId"] != shet_id for s in st["schedules"]),
          (st["members"], len(st["schedules"])))
    check("desktop: filter returned to ALL after delete", page.locator("#tabs .tab.active").get_attribute("data-filter") == "ALL")
    page.click("#settingsCloseBtn")

    # ---------- 길게 눌러 드래그: 이동 + 밀려남 + 흔들림 ----------
    # 큰아이 월요일: 학교수업 13:00~13:40, 수영 15:00~16:00 → 수영을 13:00 자리로 끌어 놓는다
    src = find_block(page, "큰아이", "월요일", "수영", "15:00")
    check("desktop: drag source block found", src is not None, src)
    grab_off_y = src["h"] / 2.0
    dst = track_point(page, "큰아이", "월요일", "13:00", grab_off_y)

    page.mouse.move(src["x"] + src["w"] / 2, src["y"] + grab_off_y)
    page.mouse.down()
    page.wait_for_timeout(150)
    check("desktop: short press does not enter drag mode",
          not page.evaluate("document.body.classList.contains('block-edit-mode')"))
    page.wait_for_timeout(420)  # 총 570ms > 400ms
    wiggle = page.evaluate("""() => {
        const other = [...document.querySelectorAll('.timetable-card[data-member-name="큰아이"] .day-track[data-day="월요일"] .schedule-block')]
            .find(b => b.querySelector('.block-subject').textContent === '학교수업');
        const cs = other ? getComputedStyle(other) : null;
        return { edit: document.body.classList.contains('block-edit-mode'),
                 drag: document.body.classList.contains('is-block-dragging'),
                 ghost: !!document.querySelector('.drag-ghost'),
                 animation: cs ? cs.animationName : '', origin: !!document.querySelector('.schedule-block.is-drag-origin') };
    }""")
    check("desktop: long press enters drag mode with ghost",
          wiggle["edit"] and wiggle["drag"] and wiggle["ghost"] and wiggle["origin"], wiggle)
    check("desktop: other blocks wiggle (block-wiggle animation)",
          "block-wiggle" in wiggle["animation"], wiggle)

    page.mouse.move(dst["x"], dst["y"], steps=10)
    page.wait_for_timeout(150)
    preview = page.evaluate("""() => {
        const slot = document.querySelector('.drop-slot');
        const card = document.querySelector('.timetable-card[data-member-name="큰아이"]');
        const school = [...card.querySelectorAll('.schedule-block')].find(b => b.querySelector('.block-subject').textContent === '학교수업');
        return { slotShown: slot && slot.style.display !== 'none', invalid: slot ? slot.classList.contains('invalid') : null,
                 shifted: school ? school.classList.contains('preview-shift') : false,
                 schoolTop: school ? school.style.top : '' };
    }""")
    check("desktop: drop slot preview shown and valid", preview["slotShown"] and preview["invalid"] is False, preview)
    check("desktop: overlapping block previews shifted", preview["shifted"], preview)
    page.screenshot(path=os.path.join(SHOTS, "desktop_02_dragging.png"))

    page.mouse.up()
    page.wait_for_timeout(300)
    st = app_state(page)
    dae = member_id(st, "큰아이")
    mon = [s for s in st["schedules"] if s["memberId"] == dae and s["day"] == "월요일"]
    by_subject = {s["subject"]: s for s in mon}
    check("desktop: dragged block moved to 13:00-14:00",
          by_subject.get("수영", {}).get("startTime") == "13:00" and by_subject.get("수영", {}).get("endTime") == "14:00", mon)
    check("desktop: overlapped block pushed down to 14:00-14:40",
          by_subject.get("학교수업", {}).get("startTime") == "14:00" and by_subject.get("학교수업", {}).get("endTime") == "14:40", mon)
    check("desktop: drag cleaned up (no ghost/edit mode)",
          page.evaluate("!document.querySelector('.drag-ghost') && !document.body.classList.contains('block-edit-mode')"))

    # ---------- 다른 요일로 이동 ----------
    src2 = find_block(page, "큰아이", "월요일", "수영", "13:00")
    grab2 = src2["h"] / 2.0
    dst2 = track_point(page, "큰아이", "수요일", "15:00", grab2)
    page.mouse.move(src2["x"] + src2["w"] / 2, src2["y"] + grab2)
    page.mouse.down()
    page.wait_for_timeout(520)
    page.mouse.move(dst2["x"], dst2["y"], steps=10)
    page.wait_for_timeout(120)
    page.mouse.up()
    page.wait_for_timeout(700)  # 드래그 직후 탭 무시(500ms)가 끝날 때까지
    st = app_state(page)
    moved = [s for s in st["schedules"] if s["memberId"] == dae and s["subject"] == "수영"]
    check("desktop: drag to another day moves the block",
          len(moved) == 1 and moved[0]["day"] == "수요일" and moved[0]["startTime"] == "15:00" and moved[0]["endTime"] == "16:00",
          moved)

    # ---------- 짧게 탭 → 편집 + 같은 과목명 일괄 변경 ----------
    school = find_block(page, "큰아이", "월요일", "학교수업", "14:00")
    page.mouse.click(school["x"] + school["w"] / 2, school["y"] + school["h"] / 2)
    page.wait_for_selector("#editModal.open")
    check("desktop: tap opens edit modal with rename-all option",
          page.locator("#modalTitle").inner_text() == "시간표 수정 / 삭제" and page.locator("#renameAllWrap").is_visible())
    page.fill("#subjectInput", "방과후학교")
    page.click("#editSaveBtn")
    page.wait_for_timeout(200)
    st = app_state(page)
    dae_schools = [s for s in st["schedules"] if s["memberId"] == dae and s["subject"] == "방과후학교"]
    check("desktop: rename-all changed same subject on other days",
          len(dae_schools) == 2 and sorted(s["day"] for s in dae_schools) == ["수요일", "월요일"], dae_schools)
    page.screenshot(path=os.path.join(SHOTS, "desktop_03_after_edits.png"))

    # ---------- JSON 내보내기 ----------
    page.click("#settingsBtn")
    page.wait_for_selector("#settingsModal.open")
    with page.expect_download() as dl_info:
        page.click("#exportFileBtn")
    dl = dl_info.value
    fname = dl.suggested_filename
    dl_path = os.path.join(HERE, "tmp_export.json")
    dl.save_as(dl_path)
    exported = json.load(open(dl_path, encoding="utf-8"))
    check("desktop: export filename is family-timetable-YYYYMMDD.json",
          fname.startswith("family-timetable-") and fname.endswith(".json"), fname)
    check("desktop: exported JSON matches app state",
          exported.get("app") == "family-timetable" and exported.get("familyName") == "김가족 시간표"
          and len(exported["members"]) == 2 and len(exported["schedules"]) == len(app_state(page)["schedules"]),
          {"members": len(exported.get("members", [])), "schedules": len(exported.get("schedules", []))})
    check("desktop: exported JSON only has expected top-level keys",
          sorted(exported.keys()) == sorted(["app", "version", "exportedAt", "familyName", "members", "schedules", "tuitions", "grid"]),
          list(exported.keys()))

    # ---------- 공유 코드 ----------
    page.click("#copyCodeBtn")
    page.wait_for_timeout(300)
    code = page.locator("#shareCodeBox").input_value()
    check("desktop: share code starts with FTT1:", code.startswith("FTT1:"), code[:30])
    try:
        decoded = json.loads(base64.b64decode(code[5:]).decode("utf-8"))
        check("desktop: share code decodes to same export", decoded["schedules"] == exported["schedules"], len(decoded["schedules"]))
    except Exception as e:
        check("desktop: share code decodes to same export", False, str(e))
    page.screenshot(path=os.path.join(SHOTS, "desktop_04_settings.png"))

    # ---------- 바꾼 뒤 공유 코드로 되돌리기 ----------
    page.fill("#familyNameInput", "바뀐 가족")
    page.click("#settingsSaveBtn")
    page.wait_for_timeout(200)
    check("desktop: name changed before import", page.locator("#familyTitle").inner_text() == "바뀐 가족")
    page.fill("#importCodeInput", code)
    page.click("#importCodeBtn")
    page.wait_for_timeout(400)  # confirm 자동 수락
    st = app_state(page)
    check("desktop: import from share code restores state",
          st["familyName"] == "김가족 시간표" and len(st["members"]) == 2
          and any(s["subject"] == "수영" and s["day"] == "수요일" and s["startTime"] == "15:00" for s in st["schedules"]),
          st["familyName"])
    check("desktop: settings modal closed after successful import",
          not page.locator("#settingsModal").evaluate("el => el.classList.contains('open')"))

    # ---------- JSON 파일 불러오기 ----------
    custom = {
        "app": "family-timetable", "version": 1,
        "familyName": "파일 가족",
        "members": [{"id": "m_one", "name": "하나", "color": "violet"}],
        "schedules": [
            {"id": "s_one", "memberId": "m_one", "day": "월요일", "startTime": "09:00", "endTime": "10:00", "subject": "아침운동"},
            {"id": "s_two", "memberId": "m_one", "day": "화요일", "startTime": "17:00", "endTime": "18:00", "subject": "피아노"},
        ],
        "tuitions": [{"id": "t_one", "memberId": "m_one", "subject": "피아노", "fee": 150000, "note": "월 15만원"}],
        "grid": {"startMin": 780, "endMin": 1110},
    }
    custom_path = os.path.join(HERE, "tmp_import.json")
    json.dump(custom, open(custom_path, "w", encoding="utf-8"), ensure_ascii=False)
    page.click("#settingsBtn")
    page.wait_for_selector("#settingsModal.open")
    page.set_input_files("#importFileInput", custom_path)
    page.wait_for_timeout(500)  # confirm 자동 수락 + FileReader
    st = app_state(page)
    check("desktop: import JSON file replaces state",
          st["familyName"] == "파일 가족" and len(st["members"]) == 1 and st["members"][0]["name"] == "하나"
          and len(st["schedules"]) == 2 and len(st["tuitions"]) == 1, st["familyName"])
    check("desktop: imported schedule before grid expands time range",
          st["grid"]["startMin"] == 540 and page.locator(".timetable-card").count() == 1, st["grid"])
    check("desktop: imported blocks rendered", page.locator(".schedule-block").count() == 2,
          page.locator(".schedule-block").count())

    # 학원비 탭 확인
    page.click('#tabs .tab[data-filter="TUITION"]')
    page.wait_for_timeout(150)
    tu_text = page.locator("#boardContainer").inner_text()
    check("desktop: tuition board shows member and total",
          "하나 학원비 내역" in tu_text and "150,000원" in tu_text and "전체 월 총합계" in tu_text, tu_text[:200])
    page.click('#tabs .tab[data-filter="ALL"]')

    # 새로고침 후 유지
    page.reload(wait_until="domcontentloaded")
    page.wait_for_selector(".timetable-card", timeout=8000)
    st = app_state(page)
    check("desktop: state persists after reload",
          page.locator("#familyTitle").inner_text() == "파일 가족" and len(st["schedules"]) == 2)
    check("desktop: still no page errors", not errors, errors)
    ctx.close()


# ============================================================================
# 2) 선택형 클라우드 동기화 (Apps Script 모의 서버)
# ============================================================================
def run_cloud(browser):
    mock = {
        "pin": "1234",
        "state": {
            "version": 1, "familyName": "구름 가족",
            "members": [{"id": "m_cloud", "name": "구름이", "color": "teal"}],
            "schedules": [
                {"id": "s_c1", "memberId": "m_cloud", "day": "월요일", "startTime": "14:00", "endTime": "15:00", "subject": "수영"},
                {"id": "s_c2", "memberId": "m_cloud", "day": "화요일", "startTime": "16:00", "endTime": "17:00", "subject": "수학"},
            ],
            "tuitions": [], "grid": {"startMin": 780, "endMin": 1110}, "updatedAt": 1111111111111,
        },
        "posts": [],
    }

    ctx = browser.new_context(viewport={"width": 1200, "height": 950})
    ctx.add_init_script(
        "try { if (!localStorage.getItem('FAMILY_TIMETABLE_V1')) {"
        f" localStorage.setItem('FAMILY_TIMETABLE_CLOUD_URL', '{CLOUD_URL}');"
        " localStorage.setItem('FAMILY_TIMETABLE_CLOUD_PIN', '1234'); } } catch(e) {}"
    )

    def cloud_route(route, request):
        headers = {"Access-Control-Allow-Origin": "*", "Content-Type": "application/json; charset=utf-8"}
        if request.method == "POST":
            try:
                body = json.loads(request.post_data or "{}")
            except Exception:
                body = {}
            if str(body.get("pin")) != mock["pin"]:
                route.fulfill(status=200, headers=headers, body=json.dumps({"status": "error", "error": "unauthorized"}))
                return
            if body.get("action") == "save" and isinstance(body.get("state"), dict):
                mock["state"] = body["state"]
                mock["posts"].append(body["state"])
                route.fulfill(status=200, headers=headers, body=json.dumps({"status": "success"}))
            else:
                route.fulfill(status=200, headers=headers, body=json.dumps({"status": "error", "message": "invalid"}))
            return
        q = parse_qs(urlparse(request.url).query)
        pin = q.get("pin", [""])[0]
        if pin != mock["pin"]:
            route.fulfill(status=200, headers=headers, body=json.dumps({"status": "error", "error": "unauthorized"}))
            return
        route.fulfill(status=200, headers=headers, body=json.dumps({"status": "success", "state": mock["state"]}))

    ctx.route("https://script.google.com/**", cloud_route)
    page = ctx.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("dialog", lambda d: d.accept())

    page.goto(BASE, wait_until="domcontentloaded")
    page.wait_for_selector(".timetable-card", timeout=8000)
    page.wait_for_function("document.getElementById('syncBadge').textContent === '클라우드 연결됨'", timeout=8000)
    page.wait_for_timeout(200)
    check("cloud: fresh device adopts remote family data",
          page.locator("#familyTitle").inner_text() == "구름 가족"
          and page.locator(".timetable-card").count() == 1
          and "구름이" in page.locator(".board-main-title").inner_text(), page.locator("#familyTitle").inner_text())
    check("cloud: badge shows connected", page.locator("#syncBadge").inner_text() == "클라우드 연결됨")

    # 로컬 수정 → 클라우드로 POST
    page.click("#topAddBtn")
    page.wait_for_selector("#editModal.open")
    page.select_option("#dayInput", "수요일")
    page.fill("#startInput", "13:00")
    page.fill("#endInput", "14:00")
    page.fill("#subjectInput", "미술")
    page.click("#editSaveBtn")
    page.wait_for_timeout(900)  # 250ms 디바운스 + POST
    pushed = [s for s in mock["state"]["schedules"] if s["subject"] == "미술"]
    check("cloud: local edit pushed to cloud", len(pushed) == 1 and len(mock["posts"]) >= 1,
          {"posts": len(mock["posts"]), "schedules": len(mock["state"]["schedules"])})

    # 클라우드가 더 새로운 변경을 가지면 동기화 시 반영
    remote2 = json.loads(json.dumps(mock["state"]))
    remote2["familyName"] = "구름 가족 2"
    remote2["updatedAt"] = int(time.time() * 1000) + 60000
    mock["state"] = remote2
    page.click("#settingsBtn")
    page.wait_for_selector("#settingsModal.open")
    page.click("#cloudSyncBtn")
    page.wait_for_timeout(600)
    check("cloud: manual sync adopts newer remote state",
          page.locator("#familyTitle").inner_text() == "구름 가족 2", page.locator("#familyTitle").inner_text())

    # 비밀번호 오류
    mock["pin"] = "9999"
    page.click("#cloudSyncBtn")
    page.wait_for_timeout(600)
    check("cloud: wrong family pin shows unauthorized badge",
          page.locator("#syncBadge").inner_text() == "비밀번호 확인", page.locator("#syncBadge").inner_text())
    mock["pin"] = "1234"
    page.click("#settingsCloseBtn")

    # 연동 해제(confirm 자동 수락) → 오프라인 배지
    page.click("#settingsBtn")
    page.click("#cloudClearBtn")
    page.wait_for_timeout(200)
    check("cloud: clearing cloud settings returns to local badge",
          page.locator("#syncBadge").inner_text() == "이 기기에 저장", page.locator("#syncBadge").inner_text())
    check("cloud: no page errors", not errors, errors)
    ctx.close()


# ============================================================================
# 3) 모바일 (390x844) + 터치 드래그
# ============================================================================
def run_mobile(browser):
    ctx = browser.new_context(
        viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True,
        user_agent="Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Mobile Safari/537.36",
    )
    page = ctx.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("dialog", lambda d: d.accept())
    page.goto(BASE, wait_until="domcontentloaded")
    page.wait_for_selector(".timetable-card", timeout=8000)

    overflow = page.evaluate("({sw: document.documentElement.scrollWidth, iw: window.innerWidth})")
    check("mobile: no horizontal overflow", overflow["sw"] <= overflow["iw"] + 1, overflow)
    check("mobile: header buttons visible in viewport",
          page.locator("#settingsBtn").is_visible() and page.locator("#topAddBtn").is_visible())
    page.screenshot(path=os.path.join(SHOTS, "mobile_01_initial.png"), full_page=False)

    # 요일 칸 탭 → 추가 모달
    page.locator('.timetable-card[data-member-name="첫째"] .day-pill[data-day="화요일"]').tap()
    page.wait_for_selector("#editModal.open")
    page.fill("#subjectInput", "태권도")
    page.fill("#startInput", "16:00")
    page.fill("#endInput", "17:00")
    page.locator("#editSaveBtn").tap()
    page.wait_for_timeout(250)
    st = app_state(page)
    added = [s for s in st["schedules"] if s["subject"] == "태권도"]
    check("mobile: tap day pill opens add modal and saves", len(added) == 1 and added[0]["day"] == "화요일", added)

    # 설정 모달이 화면을 넘지 않는지
    page.locator("#settingsBtn").tap()
    page.wait_for_selector("#settingsModal.open")
    m_over = page.evaluate("({sw: document.documentElement.scrollWidth, iw: window.innerWidth, mw: document.querySelector('#settingsModal .modal').getBoundingClientRect().width})")
    check("mobile: settings modal fits viewport", m_over["sw"] <= m_over["iw"] + 1 and m_over["mw"] <= m_over["iw"], m_over)
    page.screenshot(path=os.path.join(SHOTS, "mobile_02_settings.png"))
    page.locator("#settingsCloseBtn").tap()
    page.wait_for_timeout(150)

    # 터치 롱프레스 드래그 (CDP 터치 이벤트)
    src = find_block(page, "첫째", "화요일", "태권도", "16:00")
    grab_off_y = src["h"] / 2.0
    dst = track_point(page, "첫째", "화요일", "14:00", grab_off_y)  # 미술 14:00~15:00 자리
    cdp = ctx.new_cdp_session(page)

    def touch(type_, points):
        cdp.send("Input.dispatchTouchEvent", {"type": type_, "touchPoints": points})

    cx = src["x"] + src["w"] / 2
    cy = src["y"] + grab_off_y
    touch("touchStart", [{"x": cx, "y": cy, "id": 1, "radiusX": 4, "radiusY": 4, "force": 1}])
    page.wait_for_timeout(560)
    active = page.evaluate("({edit: document.body.classList.contains('block-edit-mode'), ghost: !!document.querySelector('.drag-ghost')})")
    check("mobile: touch long press enters drag mode", active["edit"] and active["ghost"], active)
    steps = 8
    for i in range(1, steps + 1):
        x = cx + (dst["x"] - cx) * i / steps
        y = cy + (dst["y"] - cy) * i / steps
        touch("touchMove", [{"x": x, "y": y, "id": 1, "radiusX": 4, "radiusY": 4, "force": 1}])
        page.wait_for_timeout(25)
    page.wait_for_timeout(120)
    page.screenshot(path=os.path.join(SHOTS, "mobile_03_dragging.png"))
    touch("touchEnd", [])
    page.wait_for_timeout(350)
    st = app_state(page)
    first_id = member_id(st, "첫째")
    tue = [s for s in st["schedules"] if s["memberId"] == first_id and s["day"] == "화요일"]
    by_s = {s["subject"]: s for s in tue}
    check("mobile: touch drag moved block to 14:00-15:00",
          by_s.get("태권도", {}).get("startTime") == "14:00" and by_s.get("태권도", {}).get("endTime") == "15:00", tue)
    check("mobile: overlapped art block pushed up (drag went upward)",
          by_s.get("미술", {}).get("startTime") == "13:00" and by_s.get("미술", {}).get("endTime") == "14:00", tue)
    check("mobile: no text selected after touch drag",
          page.evaluate("(window.getSelection ? window.getSelection().toString() : '') === ''"))
    check("mobile: no page errors", not errors, errors)
    page.screenshot(path=os.path.join(SHOTS, "mobile_04_after_drag.png"))
    ctx.close()


def main():
    srv = start_server()
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            run_desktop(browser)
            run_cloud(browser)
            run_mobile(browser)
            browser.close()
    finally:
        srv.shutdown()

    passed = sum(1 for ok, _, _ in results if ok)
    failed = [(n, d) for ok, n, d in results if not ok]
    print("\n==== RESULT: %d/%d passed ====" % (passed, len(results)))
    for n, d in failed:
        print("FAILED:", n, "::", str(d)[:300])
    sys.exit(0 if not failed else 1)


if __name__ == "__main__":
    main()
