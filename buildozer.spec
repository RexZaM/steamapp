[app]
title = Steam Skin Value
package.name = steamvalue
package.domain = org.rexza
source.dir = .
source.include_exts = py,png
version = 0.1
requirements = python3,kivy==2.3.0,requests,urllib3,chardet,idna,certifi,brotli
orientation = portrait
android.permissions = INTERNET
android.api = 33
android.minapi = 24
android.ndk = 25b
android.archs = arm64-v8a
android.accept_sdk_license = True
p4a.branch = v2024.01.21

[buildozer]
log_level = 2
warn_on_root = 1
