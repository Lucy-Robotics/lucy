plugins {
    id("com.android.application")
}

android {
    namespace = "com.lucyrobotics.lucy"
    compileSdk = 36
    ndkVersion = "28.2.13676358"

    defaultConfig {
        applicationId = "com.lucyrobotics.lucy"
        minSdk = 31
        targetSdk = 36
        versionCode = providers.gradleProperty("versionCode").map(String::toInt).getOrElse(1)
        versionName = rootDir.resolve("../../version.txt").readText().trim().removePrefix("v")
        ndk { abiFilters += "arm64-v8a" }
    }

    externalNativeBuild {
        cmake { path = file("src/main/cpp/CMakeLists.txt") }
    }

    signingConfigs {
        System.getenv("ANDROID_KEYSTORE")?.let { keystore ->
            create("release") {
                storeFile = file(keystore)
                storePassword = System.getenv("ANDROID_KEYSTORE_PASSWORD")
                keyAlias = System.getenv("ANDROID_KEY_ALIAS")
                keyPassword = System.getenv("ANDROID_KEYSTORE_PASSWORD")
            }
        }
    }

    buildTypes {
        release { signingConfig = signingConfigs.findByName("release") }
    }

    packaging { jniLibs { useLegacyPackaging = true } }
    androidResources { noCompress += "image" }
}

dependencies {
    implementation("org.tukaani:xz:1.12")
    testImplementation("junit:junit:4.13.2")
}
