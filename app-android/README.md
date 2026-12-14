# FirstSignal Android app (draft, NOT compiled)

Written without an Android SDK, so it has never been built or run. Open `app-android/` in Android Studio, let Gradle sync, fix any compile errors, then:

1. Run the server: `python -m server.app` (prints an operator token once).
2. Emulator uses `http://10.0.2.2:8080` (set in `app/build.gradle.kts`). For a real phone, use your PC's LAN IP.
3. JVM tests for the detection logic: `./gradlew :app:testDebugUnitTest`.

Not built yet (PRD 9.2): Keystore for the secret, cert pinning, permission rationale flow, offline queue, Vosk wiring for "I'm OK" voice cancel, "I'm OK" button UI, helper opt-in UI, latency measurement.
