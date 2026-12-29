# 가족 시간표 — 안드로이드 앱 (WebView APK)

저장소 최상단의 웹앱(`index.html`·`manifest.json`·`sw.js`·아이콘)을 그대로 담아 설치형 앱으로 만든다.
웹 쪽(GitHub Pages)은 그대로 두고, 이 `android/` 폴더만 앱 포장이다.

| 항목 | 값 |
| --- | --- |
| 앱 이름 | 가족 시간표 |
| 패키지 | `com.familytimetable.app` |
| versionCode / versionName | 1 / `1.0.0` |
| minSdk / targetSdk | 24 / 34 |

## 앱이 웹앱과 다른 점

- 웹 파일은 APK 안(`assets/www`)에 들어 있어 **인터넷이 없어도** 시간표를 열 수 있고,
  모든 데이터는 `localStorage`에 저장된다.
- 선택형 클라우드 동기화(Apps Script `fetch` GET/POST)는 WebView 설정에서 `file://` →
  `https://script.google.com` 직접 통신을 허용해 웹과 동일하게 동작한다.
- `alert()`·`confirm()` 은 안드로이드 다이얼로그로 뜬다.
- **JSON 내보내기**: `AndroidBridge.saveTextFile()` 로 기기 다운로드 폴더(`다운로드/FamilyTimetable/`)에 저장한다.
- **JSON 불러오기**: `onShowFileChooser` 로 안드로이드 파일 선택 창을 띄운다.
- **공유 코드 복사**: `AndroidBridge.copyToClipboard()` 로 클립보드에 넣는다.
- 키보드가 입력칸을 가리지 않도록 `adjustResize`, 뒤로가기는 모달 닫기 → 웹 뒤로가기 → 앱 종료 순서.

## 빌드

### Android Studio / Gradle

```
# android/ 폴더를 Android Studio 로 연다 (JDK 17, Android SDK 34 필요)
#   Android Studio: File > Open > android/  → Build > Build Bundle(s)/APK(s)
```

`copyWebAssets` 태스크가 저장소 최상단의 웹 파일을 `src/main/assets/www` 로 복사한다.

### Gradle 없이 (이 저장소에서 실제로 쓴 방법)

JDK 17 + build-tools 34 의 `aapt2`·`d8`·`zipalign`·`apksigner` 만으로 조립한다.

```bash
JAVA_HOME=/path/to/jdk-17 \
BUILD_TOOLS=/path/to/build-tools/34.0.0 \
ANDROID_JAR=/path/to/platforms/android-34/android.jar \
KS_PASS='<키 비밀번호>' \
KEYSTORE=/path/to/family-timetable.keystore \
android/tools/build-apk.sh /출력/경로/FamilyTimetable_v1.0.0.apk
```

서명 키(`*.keystore`)는 저장소에 넣지 않는다. 같은 키로 서명해야 다음 버전을 덮어쓰기 설치할 수 있다.
