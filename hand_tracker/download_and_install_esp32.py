"""Resilient ESP32 Package Downloader & Installer.

Downloads all ESP32 packages directly into Arduino15 staging cache with
automatic byte-level resume (Range header) and retry upon connection drops,
then runs arduino-cli to install.
"""
import json
import os
import subprocess
import sys
import time
import requests

# Fix windows console unicode encoding
if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ARDUINO_CLI = os.path.expanduser(
    r"~\AppData\Local\Programs\Arduino IDE\resources\app\lib\backend\resources\arduino-cli.exe"
)
STAGING_DIR = os.path.expanduser(r"~\AppData\Local\Arduino15\staging\packages")
INDEX_PATH = os.path.expanduser(r"~\AppData\Local\Arduino15\package_esp32_index.json")


def get_packages_to_download():
    with open(INDEX_PATH, "r", encoding="utf-8") as f:
        data = json.load(f)

    platform = [p for p in data["packages"][0]["platforms"] if p["version"] == "2.0.17"][0]
    packages = [
        {
            "filename": platform["archiveFileName"],
            "url": platform["url"],
            "size": int(platform["size"]),
            "name": f"ESP32 Platform Core {platform['version']}"
        }
    ]

    for td in platform["toolsDependencies"]:
        name, ver = td["name"], td["version"]
        for t in data["packages"][0]["tools"]:
            if t["name"] == name and t["version"] == ver:
                for s in t["systems"]:
                    host = s["host"].lower()
                    if any(k in host for k in ["x86_64-w64-mingw32", "i686-mingw32", "win64", "win32", "windows"]):
                        packages.append({
                            "filename": s["archiveFileName"],
                            "url": s["url"],
                            "size": int(s["size"]),
                            "name": f"{name} ({ver})"
                        })
                        break

    return packages


def download_with_resume(url, filename, expected_size, label):
    os.makedirs(STAGING_DIR, exist_ok=True)
    target_path = os.path.join(STAGING_DIR, filename)

    if os.path.exists(target_path):
        current_size = os.path.getsize(target_path)
        if current_size == expected_size:
            print(f"[OK] {label}: already fully downloaded ({current_size / (1024*1024):.1f} MB)")
            return True
        elif current_size > expected_size:
            # Corrupt / oversized
            os.remove(target_path)
            current_size = 0
    else:
        current_size = 0

    print(f"\n[*] Downloading {label}...")
    print(f"    Target: {filename} ({expected_size / (1024*1024):.1f} MB total, starting from {current_size / (1024*1024):.1f} MB)")

    max_retries = 30
    retry_delay = 3

    for attempt in range(1, max_retries + 1):
        try:
            headers = {}
            if current_size > 0:
                headers["Range"] = f"bytes={current_size}-"

            with requests.get(url, headers=headers, stream=True, timeout=15) as r:
                if r.status_code not in (200, 206):
                    headers.pop("Range", None)
                    current_size = 0
                    mode = "wb"
                else:
                    mode = "ab" if (current_size > 0 and r.status_code == 206) else "wb"
                    if mode == "wb":
                        current_size = 0

                with open(target_path, mode) as f:
                    for chunk in r.iter_content(chunk_size=65536):
                        if chunk:
                            f.write(chunk)
                            current_size += len(chunk)
                            percent = (current_size / expected_size) * 100
                            mb_curr = current_size / (1024 * 1024)
                            mb_tot = expected_size / (1024 * 1024)
                            sys.stdout.write(f"\r    --> Progress: {percent:5.1f}% ({mb_curr:.1f} MB / {mb_tot:.1f} MB)")
                            sys.stdout.flush()

            if os.path.getsize(target_path) == expected_size:
                print(f"\n[OK] Finished {filename}")
                return True

        except (requests.RequestException, IOError) as e:
            print(f"\n    [!] Connection interrupted ({e.__class__.__name__}). Retrying in {retry_delay}s... (Attempt {attempt}/{max_retries})")
            if os.path.exists(target_path):
                current_size = os.path.getsize(target_path)
            time.sleep(retry_delay)

    return os.path.getsize(target_path) == expected_size


def main():
    print("=" * 60)
    print("      RESILIENT ESP32 DOWNLOADER & INSTALLER")
    print("=" * 60)

    # Stop any hanging arduino-cli processes to release file locks
    subprocess.run(["taskkill", "/F", "/IM", "arduino-cli.exe"], capture_output=True)

    packages = get_packages_to_download()
    total_pkgs = len(packages)

    for idx, pkg in enumerate(packages, 1):
        print(f"\n--- Package [{idx}/{total_pkgs}] ---")
        ok = download_with_resume(pkg["url"], pkg["filename"], pkg["size"], pkg["name"])
        if not ok:
            print(f"\n[ERROR] Failed to download {pkg['filename']}. Please check your connection.")
            return

    print("\n" + "=" * 60)
    print("All packages downloaded into cache! Running installation...")
    print("=" * 60)

    cmd = [
        ARDUINO_CLI,
        "core",
        "install",
        "esp32:esp32@2.0.17",
        "--additional-urls",
        "https://raw.githubusercontent.com/espressif/arduino-esp32/gh-pages/package_esp32_index.json"
    ]
    res = subprocess.run(cmd, text=True, capture_output=True)
    print(res.stdout)
    if res.stderr:
        print(res.stderr)

    if res.returncode == 0:
        print("\n[SUCCESS] ESP32 core successfully installed! You can now select 'ESP32 Dev Module' in Arduino IDE.")
    else:
        print("\n[!] Installation command returned error code:", res.returncode)


if __name__ == "__main__":
    main()
