plugins { id("com.android.application"); id("org.jetbrains.kotlin.android") }
android {
    namespace = "org.firstsignal"
    compileSdk = 34
    defaultConfig {
        applicationId = "org.firstsignal"; minSdk = 26; targetSdk = 34; versionCode = 1; versionName = "0.1"
        // Server URL for the emulator (host loopback). Change for a real phone on the same Wi-Fi.
        buildConfigField("String", "SERVER_URL", "\"http://10.0.2.2:8080\"")
    }
    buildFeatures { buildConfig = true }
    compileOptions { sourceCompatibility = JavaVersion.VERSION_17; targetCompatibility = JavaVersion.VERSION_17 }
    kotlinOptions { jvmTarget = "17" }
}
dependencies {
    implementation("com.google.android.gms:play-services-location:21.3.0")
    implementation("com.alphacephei:vosk-android:0.3.47") // offline speech recognition (models bundled separately)
    testImplementation("junit:junit:4.13.2")
}
