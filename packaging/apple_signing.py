"""Sign Apple release artifacts and verify them on macOS."""

import argparse
import base64
from contextlib import contextmanager
from datetime import datetime, UTC
from fnmatch import fnmatchcase
from hashlib import sha1
import json
import os
from pathlib import Path
import plistlib
import re
from secrets import token_urlsafe
import shlex
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from all4schools import APP_NAME, BUNDLE_ID
from bundle_licenses import verify_package


MACHO_MAGIC = {bytes.fromhex(value) for value in (
    "feedface", "cefaedfe", "feedfacf", "cffaedfe", "cafebabe", "bebafeca", "cafebabf", "bfbafeca",
)}
CODE_BUNDLES = {".app", ".framework", ".xpc", ".appex", ".bundle"}
MAC_REQUIREMENT = "=anchor apple generic and certificate leaf[field.1.2.840.113635.100.6.1.13] exists"


def run(*arguments, capture=False, sensitive=False):
    command = [str(argument) for argument in arguments]
    result = subprocess.run(command, capture_output=capture or sensitive)
    if result.returncode:
        # Commands receiving credentials never print their arguments or tool output.
        details = "" if sensitive or not capture else result.stderr.decode(errors="replace").strip()
        raise SystemExit(f"{command[0]} failed (exit {result.returncode})" + (f": {details}" if details else ""))
    return result.stdout


def require_env(*names):
    missing = [name for name in names if not os.environ.get(name)]
    if missing:
        raise SystemExit("Missing signing secrets: " + ", ".join(missing))


def write_base64(path, name):
    try:
        path.write_bytes(base64.b64decode("".join(os.environ[name].split()), validate=True))
    except ValueError:
        raise SystemExit(f"Invalid Base64 in {name}") from None
    path.chmod(0o600)


@contextmanager
def apple_identity(prefix, certificate_type):
    p12_name, password_name = f"{prefix}_CERT_P12_BASE64", f"{prefix}_CERT_PASSWORD"
    require_env(p12_name, password_name, "APPLE_TEAM_ID")
    team = os.environ["APPLE_TEAM_ID"]
    if not re.fullmatch(r"[A-Z0-9]{10}", team):
        raise SystemExit("Expected a ten-character Apple Team ID")
    with TemporaryDirectory(prefix="planstunde-apple-") as directory:
        root = Path(directory)
        keychain = root / "release.keychain-db"
        p12 = root / "identity.p12"
        write_base64(p12, p12_name)
        password = token_urlsafe(32)
        original = shlex.split(run("security", "list-keychains", "-d", "user", capture=True).decode())
        run("security", "create-keychain", "-p", password, keychain, sensitive=True)
        try:
            run("security", "set-keychain-settings", "-lut", "3600", keychain, sensitive=True)
            run("security", "unlock-keychain", "-p", password, keychain, sensitive=True)
            run("security", "import", p12, "-k", keychain, "-P", os.environ[password_name],
                "-t", "cert", "-f", "pkcs12", "-T", "/usr/bin/codesign",
                "-T", "/usr/bin/security", sensitive=True)
            p12.unlink()
            run("security", "set-key-partition-list", "-S", "apple-tool:,apple:,codesign:",
                "-s", "-k", password, keychain, sensitive=True)
            run("security", "list-keychains", "-d", "user", "-s", keychain, *original, sensitive=True)
            identities = run("security", "find-identity", "-v", "-p", "codesigning", keychain, sensitive=True)
            pattern = rf'([A-F0-9]{{40}})\s+"{re.escape(certificate_type)}:[^"\n]*\({team}\)"'
            matches = re.findall(pattern, identities.decode())
            if len(matches) != 1:
                raise SystemExit(f"{p12_name} must contain one valid {certificate_type} identity for APPLE_TEAM_ID")
            yield root, keychain, matches[0], team
        finally:
            try:
                run("security", "list-keychains", "-d", "user", "-s", *original, sensitive=True)
            finally:
                run("security", "delete-keychain", keychain, sensitive=True)


def is_macho(path):
    if path.is_symlink() or not path.is_file():
        return False
    with path.open("rb") as handle:
        return handle.read(4) in MACHO_MAGIC


def relocate_mac_resources(app):
    code = app / "Contents" / "MacOS"
    resources = app / "Contents" / "Resources" / "runtime"
    for path in sorted(code.rglob("*")):
        if path.is_symlink() or not path.is_file() or is_macho(path):
            continue
        relative = path.relative_to(code)
        if "_CodeSignature" in relative.parts or any(parent.suffix in CODE_BUNDLES for parent in relative.parents):
            continue
        target = resources / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        path.rename(target)
        path.symlink_to(os.path.relpath(target, path.parent))


def verify_mac_image(image):
    run("codesign", "--verify", "--strict", "-R", MAC_REQUIREMENT, image)
    run("xcrun", "stapler", "validate", image)
    run("spctl", "--assess", "--type", "open", "--context", "context:primary-signature", "--verbose=2", image)
    with TemporaryDirectory(prefix="planstunde-image-") as directory:
        mount = Path(directory)
        run("hdiutil", "attach", "-readonly", "-nobrowse", "-mountpoint", mount, image)
        try:
            app = mount / f"{APP_NAME}.app"
            verify_package(app / "Contents/Resources/Legal")
            info = plistlib.loads((app / "Contents" / "Info.plist").read_bytes())
            if info["CFBundleIdentifier"] != BUNDLE_ID:
                raise SystemExit("Unexpected bundle identifier inside the macOS image")
            run("codesign", "--verify", "--deep", "--strict", "--all-architectures", "-R", MAC_REQUIREMENT, app)
        finally:
            run("hdiutil", "detach", mount)
    print("Verified Developer ID signatures and notarization on the macOS disk image")


def sign_mac(app, output):
    require_env("APPLE_ID", "APPLE_APP_PASSWORD")
    with apple_identity("MACOS", "Developer ID Application") as (root, keychain, identity, team):
        app = app.resolve()
        metadata = plistlib.loads((app / "Contents" / "Info.plist").read_bytes())
        if metadata["CFBundleIdentifier"] != BUNDLE_ID:
            raise SystemExit("Unexpected bundle identifier in the macOS build")
        executable = app / "Contents" / "MacOS" / metadata["CFBundleExecutable"]
        relocate_mac_resources(app)
        binaries = sorted(binary for binary in app.rglob("*") if is_macho(binary))
        if executable not in binaries:
            raise SystemExit("No main Mach-O executable found in the macOS bundle")
        containers = {parent for binary in binaries for parent in binary.parents
                      if parent != app and parent.is_relative_to(app) and parent.suffix in CODE_BUNDLES
                      and not parent.is_symlink()}
        sign = ["codesign", "--force", "--sign", identity, "--keychain", keychain, "--timestamp"]
        for path in [*(binary for binary in binaries if binary != executable),
                     *sorted(containers, key=lambda p: (-len(p.parts), str(p)))]:
            run(*sign, "--options", "runtime", path)
        entitlements = root / "qt.plist"
        entitlements.write_bytes(plistlib.dumps({"com.apple.security.cs.allow-jit": True}))
        run(*sign, "--options", "runtime", "--entitlements", entitlements, app)
        run("codesign", "--verify", "--deep", "--strict", "--all-architectures",
            "-R", MAC_REQUIREMENT, app)

        image_root = root / "image"
        image_root.mkdir()
        run("ditto", app, image_root / app.name)
        (image_root / "Applications").symlink_to("/Applications")
        run("hdiutil", "create", "-volname", APP_NAME, "-srcfolder", image_root, "-format", "UDZO", output)
        run(*sign, output)

        profile = "planstunde-notary"
        run("xcrun", "notarytool", "store-credentials", profile, "--keychain", keychain,
            "--apple-id", os.environ["APPLE_ID"], "--password", os.environ["APPLE_APP_PASSWORD"],
            "--team-id", team, sensitive=True)
        auth = ["--keychain-profile", profile, "--keychain", keychain]
        submitted = json.loads(run("xcrun", "notarytool", "submit", output,
                                   *auth, "--output-format", "json", capture=True))
        submission = submitted["id"]
        print(f"Apple notarization submission: {submission}", flush=True)
        result = json.loads(run("xcrun", "notarytool", "wait", submission, *auth,
                                "--timeout", "30m", "--output-format", "json", capture=True))
        if result.get("status") != "Accepted":
            run("xcrun", "notarytool", "log", submission, *auth)
            raise SystemExit("Apple did not accept the macOS disk image for notarization")
        run("xcrun", "stapler", "staple", output)


def ios_profile(profile, team=None):
    info = plistlib.loads(run("security", "cms", "-D", "-i", profile, capture=True))
    granted = info["Entitlements"]
    identifier = granted["application-identifier"]
    profile_team = granted["com.apple.developer.team-identifier"]
    if (identifier.partition(".")[2] != BUNDLE_ID or profile_team not in info["TeamIdentifier"]
            or team is not None and profile_team != team or "iOS" not in info.get("Platform", [])):
        raise SystemExit(f"The provisioning profile must target iOS {BUNDLE_ID} on the signing team")
    if granted.get("get-task-allow") is not False or info.get("ProvisionsAllDevices"):
        raise SystemExit("Expected an Ad Hoc or App Store Connect distribution profile")
    if info["ExpirationDate"].replace(tzinfo=UTC) <= datetime.now(UTC):
        raise SystemExit("The iOS provisioning profile has expired")
    entitlements = {key: granted[key] for key in (
        "application-identifier", "com.apple.developer.team-identifier", "get-task-allow",
    )}
    if any(fnmatchcase(identifier, group) for group in granted.get("keychain-access-groups", ())):
        entitlements["keychain-access-groups"] = [identifier]
    certificates = {sha1(cert, usedforsecurity=False).hexdigest().upper() for cert in info["DeveloperCertificates"]}
    return entitlements, certificates


def sign_ios(app, output):
    require_env("IOS_PROVISION_PROFILE_BASE64")
    with apple_identity("IOS", "Apple Distribution") as (root, keychain, identity, team):
        app = app.resolve()
        info = plistlib.loads((app / "Info.plist").read_bytes())
        if info["CFBundleIdentifier"] != BUNDLE_ID:
            raise SystemExit("Unexpected bundle identifier in the prepared iOS app")
        profile = root / "embedded.mobileprovision"
        write_base64(profile, "IOS_PROVISION_PROFILE_BASE64")
        entitlements, certificates = ios_profile(profile, team)
        if identity not in certificates:
            raise SystemExit("The iOS provisioning profile does not include the imported Apple Distribution certificate")
        shutil.copyfile(profile, app / profile.name)
        plist = root / "entitlements.plist"
        plist.write_bytes(plistlib.dumps(entitlements))
        sign = ["codesign", "--force", "--sign", identity, "--keychain", keychain, "--timestamp=none"]
        # The verified build-kit packager puts every native library in Frameworks.
        for framework in sorted((app / "Frameworks").glob("*.framework")):
            run(*sign, framework)
        run(*sign, "--entitlements", plist, "--generate-entitlement-der", app)
        run("codesign", "--verify", "--deep", "--strict", app)
        run("ditto", "-c", "-k", "--keepParent", "--norsrc", "--noextattr", app.parent, output)


def verify_ios_ipa(ipa):
    with TemporaryDirectory(prefix="planstunde-ipa-") as directory:
        root = Path(directory)
        run("ditto", "-x", "-k", ipa, root)
        app = root / "Payload" / f"{APP_NAME}.app"
        info = plistlib.loads((app / "Info.plist").read_bytes())
        if info["CFBundleIdentifier"] != BUNDLE_ID:
            raise SystemExit("Unexpected bundle identifier in the iOS archive")
        run("lipo", "-verify_arch", "arm64", app / info["CFBundleExecutable"])
        entitlements, certificates = ios_profile(app / "embedded.mobileprovision")
        run("codesign", "--verify", "--deep", "--strict", "-R", "=anchor apple generic", app)
        actual = run("codesign", "-d", "--entitlements", "-", "--xml", app, capture=True)
        if plistlib.loads(actual) != entitlements:
            raise SystemExit("The iOS signature has unexpected entitlements")
        prefix = root / "signer"
        run("codesign", "-d", f"--extract-certificates={prefix}", app, capture=True)
        certificate = prefix.with_name(prefix.name + "0").read_bytes()
        if sha1(certificate, usedforsecurity=False).hexdigest().upper() not in certificates:
            raise SystemExit("The iOS signing certificate is not authorized by the embedded profile")
    print("Verified iOS app and nested signatures, bundle ID, entitlements and provisioning profile")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for command, task in (("macos", sign_mac), ("ios", sign_ios)):
        sub = commands.add_parser(command)
        sub.add_argument("app", type=Path)
        sub.add_argument("output", type=Path)
        sub.set_defaults(task=lambda args, task=task: task(args.app, args.output.resolve()))
    for command, task in (("verify-macos", verify_mac_image), ("verify-ios", verify_ios_ipa)):
        sub = commands.add_parser(command)
        sub.add_argument("artifact", type=Path)
        sub.set_defaults(task=lambda args, task=task: task(args.artifact.resolve()))
    args = parser.parse_args()
    args.task(args)


if __name__ == "__main__":
    main()
