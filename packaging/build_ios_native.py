"""Prepare ARM64 device extensions for the iOS 15 app bundle."""

import argparse
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import tomllib
from tempfile import NamedTemporaryFile
from zipfile import ZipFile

from cffi import FFI

from mobile_inputs import ROOT, sha256

TARGET = "aarch64-apple-ios"
SUFFIX = ".cpython-315-iphoneos.so"
OPENSSL = "openssl-3.5.9"
CURL = "libcurl-impersonate-v2.3.1.arm64-apple-ios.tar.gz"


def download(url: str, digest: str, directory: Path) -> Path:
    filename = directory / url.rsplit("/", 1)[-1]
    if filename.is_file() and sha256(filename) == digest:
        return filename
    with NamedTemporaryFile(dir=directory, suffix=".partial", delete=False) as handle:
        partial = Path(handle.name)
    try:
        subprocess.run(["curl", "--fail", "--location", "--proto", "=https", "--proto-redir", "=https",
                        "--connect-timeout", "15", "--max-time", "900", "--retry", "3", "--silent", "--show-error",
                        "--output", partial, url], check=True)
        if sha256(partial) != digest:
            raise SystemExit(f"Checksum mismatch: {filename.name}")
        partial.replace(filename)
    finally:
        partial.unlink(missing_ok=True)
    return filename


def download_locked(asset: dict, directory: Path) -> Path:
    return download(asset["url"], asset["hash"].removeprefix("sha256:"), directory)


def unpack_source(archive: Path, directory: Path) -> Path:
    shutil.unpack_archive(archive, directory, filter="data")
    return directory / archive.name.removesuffix(".tar.gz")


def compiler(xcframework: Path) -> tuple[str, str, list[str]]:
    clang = subprocess.check_output(["xcrun", "--sdk", "iphoneos", "--find", "clang"], text=True).strip()
    sdk = subprocess.check_output(["xcrun", "--sdk", "iphoneos", "--show-sdk-path"], text=True).strip()
    headers = xcframework / "ios-arm64/Python.framework/Headers"
    common = [clang, "-target", "arm64-apple-ios15.0", "-isysroot", sdk, "-O2", "-fPIC",
              "-I", str(headers), "-dynamiclib", "-undefined", "dynamic_lookup"]
    return clang, sdk, common


def build_curl_extension(common: list[str], libcurl: Path, curl_source: Path, output: Path) -> None:
    curl_ffi = curl_source / "ffi"
    wrapper = curl_source / "wrapper-ios.c"
    ffi = FFI()
    ffi.cdef((curl_ffi / "cdef.c").read_text())
    ffi.set_source("curl_cffi._wrapper", '#include "shim.h"')
    ffi.emit_c_code(str(wrapper))
    curl_package = output / "curl_cffi"
    curl_package.mkdir(exist_ok=True)
    subprocess.run([
        *common, "-I", str(curl_ffi), "-I", str(libcurl / "include"),
        str(wrapper), str(curl_ffi / "shim.c"), str(libcurl / "libcurl-impersonate.a"),
        "-lc++", "-lz", "-liconv", "-lresolv", "-framework", "Security", "-framework",
        "SystemConfiguration", "-framework", "CoreFoundation", "-framework", "Network",
        "-Wl,-exported_symbol,_PyInit__wrapper", "-o", str(curl_package / f"_wrapper{SUFFIX}"),
    ], check=True)


def build_cryptography(working: Path, xcframework: Path, source: Path, openssl: Path,
                       clang: str, sdk: str, output: Path) -> None:
    # Cryptography 50's static OpenSSL workaround selects a macOS-only
    # Clang runtime for all Apple targets. Xcode already supplies the iOS runtime.
    build_script = source / "src/rust/cryptography-cffi/build.rs"
    text = build_script.read_text()
    original = 'target.contains("apple") && openssl_static'
    if text.count(original) != 1:
        raise SystemExit("The Cryptography Clang runtime workaround needs review")
    build_script.write_text(text.replace(original, 'target.ends_with("apple-darwin") && openssl_static'))

    prefix = working / "openssl-ios"
    build = working / "openssl-build"
    build.mkdir(exist_ok=True)
    env = dict(os.environ, SDKROOT=sdk, IPHONEOS_DEPLOYMENT_TARGET="15.0", CROSS_TOP=str(Path(sdk).parents[1]),
               CROSS_SDK=Path(sdk).name)
    subprocess.run(["perl", openssl / "Configure", "ios64-xcrun", "no-shared", "no-tests",
                    f"--prefix={prefix}", "--libdir=lib", "-miphoneos-version-min=15.0"],
                   cwd=build, env=env, check=True)
    subprocess.run(["make", "-j4", "build_libs"], cwd=build, env=env, check=True)
    subprocess.run(["make", "install_dev"], cwd=build, env=env, check=True)

    python_slice = xcframework / "ios-arm64"
    module_data = python_slice / "lib-arm64/python3.15"
    python_target = working / "python-target/lib/python3.15"
    python_target.mkdir(parents=True, exist_ok=True)
    for metadata in module_data.glob("_sysconfigdata*.py"):
        shutil.copyfile(metadata, python_target / metadata.name)
    # PyO3 links with -lpython3.15. The target binary's install name still
    # points to the embedded Python.framework after linking through this alias.
    python_library = python_target / "libpython3.15.dylib"
    python_library.unlink(missing_ok=True)
    python_library.symlink_to(python_slice / "Python.framework/Python")
    headers = python_slice / "Python.framework/Headers"
    cflags = shlex.join(["-target", "arm64-apple-ios15.0", "-isysroot", sdk, "-I", str(headers)])
    cargo_target = working / "cargo-target"
    env.update(PYO3_CROSS="1", PYO3_CROSS_PYTHON_VERSION="3.15", PYO3_CROSS_LIB_DIR=str(python_target),
               OPENSSL_DIR=str(prefix), OPENSSL_STATIC="1", CC_aarch64_apple_ios=clang,
               CFLAGS_aarch64_apple_ios=cflags, CC_SHELL_ESCAPED_FLAGS="1",
               CARGO_TARGET_AARCH64_APPLE_IOS_LINKER=clang, CARGO_TARGET_DIR=str(cargo_target),
               CARGO_TARGET_AARCH64_APPLE_IOS_RUSTFLAGS="-C link-arg=-undefined -C link-arg=dynamic_lookup")
    subprocess.run(["rustup", "target", "add", TARGET], check=True)
    subprocess.run(["cargo", "build", "--locked", "--release", "--target", TARGET, "--jobs", "4",
                    "--manifest-path", source / "src/rust/Cargo.toml", "--features", "pyo3/extension-module"],
                   cwd=source, env=env, check=True)
    bindings = output / "cryptography/hazmat/bindings"
    bindings.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(cargo_target / TARGET / "release/libcryptography_rust.dylib", bindings / "_rust.abi3.so")


def prepare_native(working: Path, xcframework: Path) -> Path:
    working.mkdir(parents=True, exist_ok=True)
    output = working / "packages"
    output.mkdir(exist_ok=True)
    pins = {item["name"]: item for item in tomllib.loads((ROOT / "uv.lock").read_text())["package"]}
    cffi_wheel = next(item for item in pins["cffi"]["wheels"]
                      if item["url"].endswith("-cp315-cp315-ios_13_0_arm64_iphoneos.whl"))
    with ZipFile(download_locked(cffi_wheel, working)) as wheel:
        (output / f"_cffi_backend{SUFFIX}").write_bytes(wheel.read(f"_cffi_backend{SUFFIX}"))

    curl_source = unpack_source(download_locked(pins["curl-cffi"]["sdist"], working), working)
    libcurl = working / "libcurl-ios"
    shutil.unpack_archive(download(
        f"https://github.com/lexiforest/curl-impersonate/releases/download/v2.3.1/{CURL}",
        "16a3095fe0b107af2007be22b87c9f594658a04a22ad694abfd460f9bd70743e", working,
    ), libcurl, filter="data")
    clang, sdk, common = compiler(xcframework)
    build_curl_extension(common, libcurl, curl_source, output)

    crypto = unpack_source(download_locked(pins["cryptography"]["sdist"], working), working)
    openssl = unpack_source(download(
        f"https://github.com/openssl/openssl/releases/download/{OPENSSL}/{OPENSSL}.tar.gz",
        "603f5602e2eef00d77fbd429d34dcd5822bb301757a1bc9cdb24c670f1eb859a", working,
    ), working)
    build_cryptography(working, xcframework, crypto, openssl, clang, sdk, output)
    return output


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("xcframework", "libffi", "libcurl", "cffi-source", "curl-source", "output"):
        parser.add_argument(f"--{option}", type=Path, required=True)
    config = parser.parse_args()
    _, _, common = compiler(config.xcframework)
    config.output.mkdir(parents=True, exist_ok=True)
    subprocess.run([
        *common, "-I", str(config.libffi / "include"),
        "-DFFI_BUILDING=1", "-DUSE__THREAD", "-DHAVE_SYNC_SYNCHRONIZE",
        "-DFFI_AVAILABLE_APPLE=1", "-DFFI_EXEC_TRAMPOLINE_TABLE=1",
        str(config.cffi_source / "src/c/_cffi_backend.c"), str(config.libffi / "lib/libffi.a"),
        "-o", str(config.output / f"_cffi_backend{SUFFIX}"),
    ], check=True)
    build_curl_extension(common, config.libcurl, config.curl_source, config.output)


if __name__ == "__main__":
    main()
