/**
 * 가족 시간표 — 선택형 클라우드 동기화용 Google Apps Script 템플릿
 *
 * 이 파일은 각 가족이 자기 Google 계정에 직접 만들어 쓰는 서버입니다.
 * 시간표 전체(가족 이름·구성원·일정·학원비)를 JSON 한 덩어리로 구글 시트의
 * "data" 시트 A1 셀에 저장하고, 앱은 가족 비밀번호(pin)가 맞을 때만 읽고 씁니다.
 *
 * 설정 방법
 *  1. 구글 시트(빈 스프레드시트)를 하나 새로 만듭니다.
 *  2. 확장 프로그램 → Apps Script 를 열고 이 파일 내용을 붙여넣습니다.
 *  3. 프로젝트 설정(톱니바퀴) → 스크립트 속성 → 속성 추가:
 *       속성 이름: APP_PIN
 *       값:       가족만 아는 비밀번호 (예: 4자리 이상)
 *  4. 배포 → 새 배포 → 유형 선택 "웹 앱"
 *       실행 사용자: 나
 *       액세스 권한: 모든 사용자
 *     → 배포 후 나오는 웹 앱 URL(…/exec)을 복사합니다.
 *  5. 시간표 앱 → ⚙️ 설정 → 클라우드 동기화(선택)에 URL과 같은 비밀번호를 입력합니다.
 *
 * 주의
 *  - 스프레드시트와 이 스크립트는 공개하지 마세요. 공개되는 것은 웹 앱 응답뿐이고,
 *    비밀번호가 맞지 않으면 아무 내용도 돌려주지 않습니다.
 *  - 여러 기기에서 동시에 고치면 마지막에 저장된 내용이 남습니다.
 */

const DATA_SHEET = 'data';

function isAuthorized_(payload) {
  const expected = PropertiesService.getScriptProperties().getProperty('APP_PIN');
  if (!expected) return false;
  const pin = payload && payload.pin !== undefined && payload.pin !== null ? String(payload.pin) : '';
  return pin.length > 0 && pin === String(expected);
}

function jsonOut_(obj) {
  return ContentService.createTextOutput(JSON.stringify(obj))
    .setMimeType(ContentService.MimeType.JSON);
}

function getDataSheet_() {
  const ss = SpreadsheetApp.getActiveSpreadsheet();
  let sheet = ss.getSheetByName(DATA_SHEET);
  if (!sheet) {
    sheet = ss.insertSheet(DATA_SHEET);
    sheet.getRange('A1').setValue('');
  }
  return sheet;
}

// [시트 → 앱] 저장된 시간표 JSON 읽기 (GET ?pin=...)
function doGet(e) {
  const payload = e && e.parameter ? { pin: e.parameter.pin } : {};
  if (!isAuthorized_(payload)) {
    return jsonOut_({ ok: false, status: 'error', error: 'unauthorized' });
  }
  try {
    const sheet = getDataSheet_();
    const raw = String(sheet.getRange('A1').getValue() || '').trim();
    if (!raw) return jsonOut_({ status: 'success', state: null });
    let state;
    try { state = JSON.parse(raw); } catch (err) { state = null; }
    return jsonOut_({ status: 'success', state: state });
  } catch (err) {
    return jsonOut_({ status: 'error', message: String(err) });
  }
}

// [앱 → 시트] 시간표 JSON 전체 저장 (POST { pin, action: 'save', state: {...} })
function doPost(e) {
  const lock = LockService.getScriptLock();
  lock.waitLock(10000); // 동시 저장 충돌 방지
  try {
    let payload = {};
    try { payload = JSON.parse(e && e.postData ? e.postData.contents : '{}'); } catch (err) {}
    if (!isAuthorized_(payload)) {
      return jsonOut_({ ok: false, status: 'error', error: 'unauthorized' });
    }
    if (payload.action !== 'save' || !payload.state || typeof payload.state !== 'object') {
      return jsonOut_({ status: 'error', message: 'invalid payload' });
    }
    const text = JSON.stringify(payload.state);
    if (text.length > 45000) {
      return jsonOut_({ status: 'error', message: 'too large' });
    }
    const sheet = getDataSheet_();
    sheet.getRange('A1').setValue(text);
    return jsonOut_({ status: 'success', updatedAt: payload.state.updatedAt || null });
  } catch (err) {
    return jsonOut_({ status: 'error', message: String(err) });
  } finally {
    lock.releaseLock();
  }
}
