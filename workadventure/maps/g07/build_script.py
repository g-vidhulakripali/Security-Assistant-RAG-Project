from pathlib import Path
import shutil
import subprocess
import zipfile


root = Path(__file__).resolve().parent
room = root / "room"
maps = root.parents[2] / "repos" / "maps"


def package():
    files = ("g07.wam", "map.tmj", "g07.png", "script.js")
    with zipfile.ZipFile(root / "g07.zip", "w", zipfile.ZIP_DEFLATED) as archive:
        for name in files:
            archive.write(room / name, name)


def build_script():
    if not (maps / "script_snippets/api/room.m4").is_file():
        raise SystemExit("Missing room macros in repos/maps")

    m4 = shutil.which("m4") or Path.home() / ".local/share/g07/m4/usr/bin/m4"
    if not Path(m4).is_file():
        raise SystemExit("GNU m4 is required to build the room script")

    source = subprocess.check_output(
        [m4, "--fatal-warnings", root / "g07.m4"], cwd=maps, text=True
    )
    source = "\n".join(line.rstrip() for line in source.strip().splitlines()) + "\n"
    subprocess.run(["node", "--check"], input=source, text=True, check=True)
    (room / "script.js").write_bytes(source.encode("utf-8"))


if __name__ == "__main__":
    build_script()
    subprocess.run(["node", root / "test.cjs"], check=True)
    package()
