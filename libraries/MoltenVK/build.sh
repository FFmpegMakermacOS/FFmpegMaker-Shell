# Build the Vulkan backend with explicit RAM paths for Xcode output and caches.
molten_build() {
    helper molten-prepare "$src"
    # Build the dependencies first then the static MoltenVK target.
    for project_scheme in external static; do
        if [ "$project_scheme" = external ]; then project=$src/ExternalDependencies.xcodeproj; scheme=ExternalDependencies-macOS
        else project=$src/MoltenVK/MoltenVK.xcodeproj; scheme=FFmpegMaker-Static; fi
        run "$DEVELOPER_DIR/usr/bin/xcodebuild" -project "$project" -scheme "$scheme" -derivedDataPath "$build/derived" \
            -destination 'generic/platform=macOS' -configuration Release -sdk macosx -jobs "$FFM_JOBS" \
            "ARCHS=$build_arch" ONLY_ACTIVE_ARCH=NO MACOSX_DEPLOYMENT_TARGET=13.0 CODE_SIGNING_ALLOWED=NO \
            "SYMROOT=$build/products" "OBJROOT=$build/objects" "SHARED_PRECOMPS_DIR=$root/cache/pch" \
            "MODULE_CACHE_DIR=$root/cache/modules" "SDK_STAT_CACHE_DIR=$root/cache/sdk" "CACHE_ROOT=$root/cache/xcode" \
            "CLANG_MODULES_BUILD_SESSION_FILE=$root/cache/modules/Session.modulevalidation" CLANG_ENABLE_COMPILE_CACHE=NO \
            CLANG_ENABLE_MODULES=NO CLANG_ENABLE_EXPLICIT_MODULES=NO COMPILER_INDEX_STORE_ENABLE=NO INDEX_ENABLE_DATA_STORE=NO build
    done
    helper molten-install "$build"
}
molten_build
