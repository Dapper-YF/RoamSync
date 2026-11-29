import org.jetbrains.kotlin.gradle.dsl.JvmTarget
import java.util.Properties
import java.net.URI

val localEnvironment = Properties().apply {
    val environmentFile = rootProject.file("../.env")
    if (environmentFile.exists()) environmentFile.reader(Charsets.UTF_8).use { load(it) }
}
fun publicMapValue(name: String): String = "\"" + (System.getenv(name) ?: localEnvironment.getProperty(name, "")).trim().trim('"', '\'').replace("\\", "\\\\").replace("\"", "\\\"") + "\""

val configuredApiBaseUrl = (System.getenv("ANDROID_API_BASE_URL")
    ?: localEnvironment.getProperty("ANDROID_API_BASE_URL", "http://127.0.0.1:3000/"))
    .trim().trim('"', '\'').trimEnd('/') + "/"
val apiUri = URI(configuredApiBaseUrl)
val accountMode = (System.getenv("ANDROID_ACCOUNT_MODE")
    ?: localEnvironment.getProperty("ANDROID_ACCOUNT_MODE", "false")).trim().equals("true", ignoreCase = true)
val signingVariables = listOf("ANDROID_SIGNING_STORE_FILE", "ANDROID_SIGNING_STORE_PASSWORD",
    "ANDROID_SIGNING_KEY_ALIAS", "ANDROID_SIGNING_KEY_PASSWORD").associateWith { System.getenv(it) }
val releaseSigningRequested = signingVariables.values.any { !it.isNullOrBlank() }
require(!releaseSigningRequested || signingVariables.values.all { !it.isNullOrBlank() }) {
    "Provide all four ANDROID_SIGNING_* variables to sign a release APK"
}
require(apiUri.scheme in setOf("http","https") && !apiUri.host.isNullOrBlank() &&
    apiUri.rawUserInfo == null && apiUri.rawQuery == null && apiUri.rawFragment == null &&
    (apiUri.port == -1 || apiUri.port in 1..65535)) { "ANDROID_API_BASE_URL must be a valid service URL" }
require(if (accountMode) apiUri.scheme == "https" && apiUri.rawPath == "/roamsync/"
    else apiUri.rawPath == "/" && (apiUri.scheme == "https" || apiUri.host in setOf("127.0.0.1", "localhost", "[::1]"))) {
    "Account builds require https://<host>/roamsync/; legacy builds require a root HTTPS or loopback origin"
}

plugins {
    alias(libs.plugins.android.application)
    alias(libs.plugins.kotlin.android)
    alias(libs.plugins.kotlin.compose)
    alias(libs.plugins.kotlin.serialization)
    alias(libs.plugins.kotlin.kapt)
    alias(libs.plugins.hilt)
}

android {
    namespace = "com.roamsync.app"
    compileSdk = 36

    defaultConfig {
        applicationId = if (accountMode) "com.roamsync.app.accounttest" else "com.roamsync.app"
        minSdk = 26
        targetSdk = 36
        versionCode = 2
        versionName = "0.2.0"
        buildConfigField("String", "API_BASE_URL", "\"$configuredApiBaseUrl\"")
        buildConfigField("boolean", "ACCOUNT_MODE", accountMode.toString())
        buildConfigField("String", "AMAP_WEB_KEY", publicMapValue("AMAP_WEB_KEY"))
        buildConfigField("String", "AMAP_ANDROID_KEY", publicMapValue("AMAP_ANDROID_KEY"))
        manifestPlaceholders["AMAP_ANDROID_KEY"] = (System.getenv("AMAP_ANDROID_KEY") ?: localEnvironment.getProperty("AMAP_ANDROID_KEY", "")).trim().trim('"', '\'')
        buildConfigField("String", "AMAP_SECURITY_CODE", publicMapValue("AMAP_SECURITY_CODE"))

        testInstrumentationRunner = "com.roamsync.app.smoke.NativeSmokeInstrumentation"
    }

    signingConfigs {
        if (releaseSigningRequested) create("configuredRelease") {
            storeFile = file(requireNotNull(signingVariables["ANDROID_SIGNING_STORE_FILE"]))
            storePassword = signingVariables["ANDROID_SIGNING_STORE_PASSWORD"]
            keyAlias = signingVariables["ANDROID_SIGNING_KEY_ALIAS"]
            keyPassword = signingVariables["ANDROID_SIGNING_KEY_PASSWORD"]
        }
    }
    buildTypes {
        debug {
            applicationIdSuffix = ".v2preview"
        }
        release {
            if (releaseSigningRequested) signingConfig = signingConfigs.getByName("configuredRelease")
            isMinifyEnabled = false
            proguardFiles(
                getDefaultProguardFile("proguard-android-optimize.txt"),
                "proguard-rules.pro",
            )
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    buildFeatures {
        compose = true
        buildConfig = true
    }
}

kotlin {
    compilerOptions {
        jvmTarget.set(JvmTarget.JVM_17)
    }
}

kapt {
    correctErrorTypes = true
}

dependencies {
    val composeBom = platform(libs.androidx.compose.bom)
    implementation(composeBom)
    androidTestImplementation(composeBom)

    implementation(libs.androidx.activity.compose)
    implementation(libs.androidx.lifecycle.runtime.ktx)
    implementation(libs.androidx.lifecycle.runtime.compose)
    implementation(libs.androidx.lifecycle.viewmodel.compose)
    implementation(libs.androidx.compose.ui)
    implementation(libs.androidx.compose.ui.tooling.preview)
    implementation(libs.androidx.compose.material3)
    implementation(libs.hilt.android)
    kapt(libs.hilt.compiler)
    implementation(libs.retrofit.core)
    implementation(libs.retrofit.serialization)
    implementation(libs.okhttp)
    implementation(libs.okhttp.logging)
    implementation(libs.kotlinx.serialization.json)
    implementation(libs.kotlinx.coroutines.android)
    implementation(libs.androidx.datastore.preferences)
    // Official AMap Navigation SDK V11.2.100 combined package.  It bundles
    // navigation, 3D map, location and search; keep this exact release pinned.
    implementation("com.amap.api:navi-3dmap-location-search:11.2.100_3dmap11.2.100_loc11.2.100_sea9.8.1")

    debugImplementation(libs.androidx.compose.ui.tooling)
    testImplementation(libs.junit)
    testImplementation("org.jetbrains.kotlinx:kotlinx-coroutines-test:1.10.2")
}
