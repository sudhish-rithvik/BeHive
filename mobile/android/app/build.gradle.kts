import java.util.Properties

plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
    id("org.jetbrains.kotlin.plugin.compose")
}

val localProperties = Properties()
val localPropertiesFile = rootProject.file("local.properties").takeIf { it.exists() }
    ?: project.file("local.properties").takeIf { it.exists() }
if (localPropertiesFile != null && localPropertiesFile.exists()) {
    localPropertiesFile.inputStream().use { localProperties.load(it) }
}

val behiveApiUrl: String = localProperties.getProperty("BEHIVE_API_URL")
    ?: System.getenv("BEHIVE_API_URL")
    ?: ""
val behiveDemoApiKey: String = localProperties.getProperty("BEHIVE_DEMO_API_KEY")
    ?: System.getenv("BEHIVE_DEMO_API_KEY")
    ?: ""

android { 
    namespace = "com.behive.app"
    compileSdk = 35
    defaultConfig { 
        applicationId = "com.behive.app"
        minSdk = 24
        targetSdk = 35
        versionCode = 1
        versionName = "1.0" 

        buildConfigField("String", "BEHIVE_API_URL", "\"${behiveApiUrl.replace("\"", "\\\"")}\"")
        buildConfigField("String", "BEHIVE_DEMO_API_KEY", "\"${behiveDemoApiKey.replace("\"", "\\\"")}\"")
    }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    kotlinOptions {
        jvmTarget = "17"
    }
    buildFeatures { 
        compose = true
        buildConfig = true 
    }
}

dependencies {
    implementation(platform("androidx.compose:compose-bom:2024.12.01"))
    implementation("androidx.core:core-ktx:1.15.0")
    implementation("androidx.activity:activity-compose:1.10.0")
    implementation("androidx.lifecycle:lifecycle-runtime-ktx:2.8.7")
    implementation("androidx.security:security-crypto:1.1.0-alpha06")
    implementation("androidx.compose.ui:ui")
    implementation("androidx.compose.ui:ui-graphics")
    implementation("androidx.compose.ui:ui-tooling-preview")
    implementation("androidx.compose.material3:material3")
    debugImplementation("androidx.compose.ui:ui-tooling")
}
