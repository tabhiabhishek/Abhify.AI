# 8.10 "optimized" build: shrink library code, keep everything of Abhify itself.
# Conservative on purpose: the app's own classes stay (native methods, workers, reflection-free JSON), and names are
# not obfuscated so crash reports (CrashNote, ApplicationExitInfo) stay readable.
-dontobfuscate
-keep class ai.abhify.android.** { *; }
-keepclasseswithmembernames class * { native <methods>; }

# Vosk (offline wake word) uses JNA, which finds Java classes and methods by name from native code.
-keep class org.vosk.** { *; }
-keep class com.sun.jna.** { *; }
-keepclassmembers class * extends com.sun.jna.** { public *; }
-dontwarn java.awt.**
-dontwarn com.sun.jna.**

# Attributes some libraries read at runtime.
-keepattributes Signature,InnerClasses,EnclosingMethod,*Annotation*,SourceFile,LineNumberTable

# PDF reading (PdfBox-Android) is core (Documents): kept whole. Its optional extras (JPEG2000, certificate-encrypted
# PDFs via Bouncy Castle) are not part of the app and are never called without them.
-keep class com.tom_roush.** { *; }
-dontwarn com.gemalto.jp2.**
-dontwarn org.bouncycastle.**
