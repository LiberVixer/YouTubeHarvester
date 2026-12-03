"""Install a private DEB payload and preserve the existing source user's data."""

import argparse
import hashlib
import json
import os
import shlex
import shutil
import subprocess
import tempfile
from pathlib import Path


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None


def main():
    parser = argparse.ArgumentParser()
    for name in ("deb", "repository", "target", "backup"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    repo, target, backup = (
        args.repository.resolve(),
        args.target.resolve(),
        args.backup.resolve(),
    )
    if target.exists() or backup.exists():
        raise FileExistsError("Installation and backup destinations must be new")
    desktop = Path.home() / ".local/share/applications/yt-harvester.desktop"
    launcher = Path.home() / ".local/bin/yt-harvester"
    config = Path.home() / ".config/YTD"
    protected = [
        repo / ".env",
        config / "settings.json",
        config / "schedules.json",
        repo / "channel_rules.json",
        repo / "channels.txt",
        repo / "queue.txt",
        repo / "yt_archive.txt",
        repo / "archive_details.jsonl",
    ]
    before = {str(p): digest(p) for p in protected}
    backup.mkdir(parents=True, mode=0o700)
    for index, path in enumerate([*protected, desktop, launcher]):
        if path.is_file():
            shutil.copy2(path, backup / f"{index}-{path.name}")
    report = {
        "target": str(target),
        "deb": str(args.deb.resolve()),
        "debSha256": digest(args.deb),
        "settingsBefore": before,
        "installed": False,
        "rollback": str(backup),
    }
    (backup / "install.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent) as temporary:
        subprocess.run(["dpkg-deb", "-x", str(args.deb), temporary], check=True)
        payload = Path(temporary) / "opt/yt-harvester"
        assert (
            digest(payload / "FoxicMP/foxicmp-qt")
            == "583af73d7994c910d550ce7b0ed630edb38ccdd30ab6e423d385a74350f874e7"
        )
        shutil.copytree(repo / ".venv", payload / ".venv", symlinks=True)
        subprocess.run(
            [str(payload / ".venv/bin/python"), "-m", "compileall", "-q", str(payload)],
            check=True,
        )
        payload.rename(target)
    env = {
        "YTD_APP_DIR": target,
        "YTD_DATA_DIR": repo,
        "YTD_CONFIG_DIR": repo,
        "YTD_CACHE_DIR": Path.home() / ".cache/YTD",
        "YTD_ENV_FILE": repo / ".env",
        "YTD_SETTINGS_FILE": config / "settings.json",
        "YTD_SCHEDULES_FILE": config / "schedules.json",
        "YTD_CHANNEL_RULES_FILE": repo / "channel_rules.json",
        "YTD_QUICK_REQUEST_FILE": config / "requests/quick_download.request",
        "YTD_SHOW_MAIN_REQUEST_FILE": config / "requests/show_main.request",
        "YTD_COMPLETION_EVENT_DIR": config / "completion-events",
    }
    entry = target / "run-installed.sh"
    entry.write_text(
        "#!/bin/sh\n"
        + "".join(
            f"export {key}={shlex.quote(str(value))}\n" for key, value in env.items()
        )
        + f'exec {shlex.quote(str(target / "start_tray.sh"))} "$@"\n',
        encoding="utf-8",
    )
    entry.chmod(0o755)
    launcher.parent.mkdir(parents=True, exist_ok=True)
    staged = launcher.with_name(launcher.name + ".installing")
    staged.write_text(
        "#!/bin/sh\nexec " + shlex.quote(str(entry)) + ' "$@"\n', encoding="utf-8"
    )
    staged.chmod(0o755)
    os.replace(staged, launcher)
    desktop_text = (
        desktop.read_text()
        if desktop.is_file()
        else "[Desktop Entry]\nType=Application\nName=YouTube Harvester\nTerminal=false\nCategories=Network;\n"
    )
    lines = []
    for line in desktop_text.splitlines():
        if line.startswith(("Exec=", "Exec[")):
            line = line.split("=", 1)[0] + "=" + str(launcher)
        if line.startswith(("Icon=", "Icon[")):
            line = line.split("=", 1)[0] + "=" + str(target / "assets/YTH-logo.png")
        lines.append(line)
    desktop.write_text("\n".join(lines) + "\n", encoding="utf-8")
    assert all(digest(Path(path)) == value for path, value in before.items()), (
        "User data changed during installation"
    )
    report.update(
        installed=True,
        settingsUnchanged=True,
        launcher=str(launcher),
        desktop=str(desktop),
        playerSha256=digest(target / "FoxicMP/foxicmp-qt"),
    )
    (backup / "install.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8"
    )
    print(
        json.dumps(
            {
                "installed": True,
                "target": str(target),
                "settingsUnchanged": True,
                "backup": str(backup),
            }
        )
    )


if __name__ == "__main__":
    main()
