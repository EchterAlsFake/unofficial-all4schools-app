"""Publish the selected verified desktop artifacts from an identified GitHub Actions run."""

import base64
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory

PACKAGES = ("Planstunde-windows-x86_64.zip", "Planstunde-macos-arm64.dmg", "Planstunde-linux-x86_64.tar.xz")


def gh(*args):
    return subprocess.check_output(["gh", *args], text=True)


def publish():
    repo = os.environ["GITHUB_REPOSITORY"]
    destination = os.environ["DESTINATION"]
    if destination not in {"github", "github-and-updates"}:
        raise ValueError("Invalid publication destination")
    run = os.environ["SOURCE_RUN"]
    if not run.isdecimal():
        raise ValueError("Expected a workflow run ID")
    record = json.loads(gh("api", f"repos/{repo}/actions/runs/{run}"))
    if (record["event"] != "workflow_dispatch" or record["head_branch"] != "main"
            or record["head_repository"]["full_name"] != repo
            or record["path"] != ".github/workflows/build-release.yml"
            or (run != os.environ["GITHUB_RUN_ID"] and record["conclusion"] != "success")):
        raise ValueError("Expected a verified release build on main")
    with TemporaryDirectory() as temporary:
        directory = Path(temporary)
        def download(name):
            gh("run", "download", run, "--name", name, "--dir", str(directory), "--repo", repo)
        download("release-identity")
        identity = json.loads((directory / "identity.json").read_bytes())
        version, channel = identity["version"], identity["channel"]
        if channel not in {"stable", "beta"} or not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version):
            raise ValueError("Invalid build identity")
        tag = f"v{version}" + ("-beta" if channel == "beta" else "")
        assets = {}
        packages = {}
        selected = identity["packages"]
        if not selected or len(set(selected)) != len(selected) or not set(selected) <= set(PACKAGES):
            raise ValueError("Invalid selected package set")
        for name in selected:
            download(name)
            path = directory / name
            with path.open("rb") as f:
                digest = hashlib.file_digest(f, "sha256").hexdigest()
            checksum = directory / (name + ".sha256")
            if checksum.read_text() != f"{digest}  {name}\n" or not 0 < path.stat().st_size <= 512 * 1024**2:
                raise ValueError(f"Invalid release package {name}")
            assets[name] = digest
            assets[checksum.name] = hashlib.sha256(checksum.read_bytes()).hexdigest()
            packages[name] = digest
        if destination == "github-and-updates":
            manifest = dict(app="planstunde", channel=channel, version=version, packages=packages,
                            commit=record["head_sha"], run_id=run)
            data = json.dumps(manifest, sort_keys=True, separators=(",", ":")).encode()
            from cryptography.hazmat.primitives.serialization import load_pem_private_key
            key = load_pem_private_key(os.environ["FEED_AUTHORIZATION_KEY"].encode(), password=None)
            marker = directory / "desktop-feed.json"
            marker.write_text(json.dumps({"signed": base64.b64encode(data).decode(),
                                          "signature": base64.b64encode(key.sign(data)).decode()}))
            assets[marker.name] = hashlib.sha256(marker.read_bytes()).hexdigest()
        # gh release view cannot reliably resolve drafts created before a tag exists.
        releases = json.loads(gh("api", "--paginate", "--slurp", f"repos/{repo}/releases?per_page=100"))
        if destination == "github-and-updates":
            for page in releases:
                for prior in page:
                    prior_tag = re.fullmatch(r"v([0-9]+\.[0-9]+\.[0-9]+)(-beta)?", prior["tag_name"])
                    if (prior_tag and not prior["draft"] and bool(prior_tag[2]) == (channel == "beta")
                            and any(a["name"] == "desktop-feed.json" for a in prior["assets"])
                            and tuple(map(int, prior_tag[1].split("."))) > tuple(map(int, version.split(".")))):
                        raise ValueError(f"{channel} already has a newer published update")
        matches = [r for page in releases for r in page if r["tag_name"] == tag]
        if len(matches) > 1:
            raise ValueError("Ambiguous release tag")
        if not matches:
            # An unrelated existing Git tag would override --target.
            refs = json.loads(gh("api", f"repos/{repo}/git/matching-refs/tags/{tag}"))
            if any(r["ref"] == f"refs/tags/{tag}" for r in refs):
                raise ValueError("Release tag already exists")
            gh("release", "create", tag, "--draft", "--target", record["head_sha"], "--title", f"Planstunde {tag}",
               "--notes", f"Verified desktop build from Actions run {run}.", "--repo", repo,
               *(["--prerelease"] if channel == "beta" else []))
        release = json.loads(gh("release", "view", tag, "--repo", repo, "--json",
                                "assets,isDraft,isPrerelease,targetCommitish"))
        if release["targetCommitish"] != record["head_sha"] or release["isPrerelease"] != (channel == "beta"):
            raise ValueError("Existing release belongs to another build")
        existing = {a["name"]: a["digest"] for a in release["assets"]}
        if any(name not in assets or digest != "sha256:" + assets[name] for name, digest in existing.items()):
            raise ValueError("Release already contains different bytes")
        missing = [directory / name for name in assets if name not in existing]
        if missing:
            if not release["isDraft"]:
                raise ValueError("Published releases are immutable")
            gh("release", "upload", tag, *map(str, missing), "--repo", repo)
        if release["isDraft"]:
            gh("release", "edit", tag, "--draft=false", "--repo", repo)
        print(f"Published {tag} from run {run}")


if __name__ == "__main__":
    publish()
