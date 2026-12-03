[app]
title = Digibound
package.name = digibound
package.domain = com.neurofragmentation
source.dir = .
source.include_exts = py,png,kv,json,xml
source.exclude_dirs = tests,docs,bin,.github,.buildozer
version = 1.0.0
requirements = python3,kivy==2.3.0,pyjnius,android
orientation = portrait
fullscreen = 0
icon.filename = %(source.dir)s/assets/icon.png
presplash.filename = %(source.dir)s/assets/presplash.png
presplash.color = #04050F

android.api = 34
android.minapi = 26
android.ndk = 25b
android.archs = arm64-v8a, armeabi-v7a
android.accept_sdk_license = True
android.allow_backup = False

# Permissions: package visibility, installing/removing packages and public folder access.
android.permissions = QUERY_ALL_PACKAGES, REQUEST_INSTALL_PACKAGES, REQUEST_DELETE_PACKAGES, MANAGE_EXTERNAL_STORAGE, READ_EXTERNAL_STORAGE, WRITE_EXTERNAL_STORAGE

# FileProvider (sharing) and apksig (signing clones).
android.enable_androidx = True
android.gradle_dependencies = androidx.core:core:1.9.0, com.android.tools.build:apksig:8.1.0
android.extra_manifest_application_arguments = manifest/provider.xml
android.add_resources = res
android.res_xml = res/xml/file_paths.xml

[buildozer]
log_level = 2
warn_on_root = 1
