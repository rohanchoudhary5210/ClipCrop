import os
import sys
import types

import pytest

from core import downloads, paths


def _fake_run(calls, code=0, err=""):
    return lambda cmd, **kw: calls.append(cmd) or types.SimpleNamespace(returncode=code, stdout="", stderr=err)


def test_coded_tools_are_listed():
    ids = [c["id"] for c in downloads.COMPONENTS if c["group"] == "Coded animations"]
    assert ids == ["manim", "hyperframes", "remotion", "rapier", "librosa"]


def test_manim_installed_when_manimlib_importable(monkeypatch):
    monkeypatch.setattr(downloads.importlib.util, "find_spec", lambda n: object() if n == "manimlib" else None)
    assert downloads.installed("manim")
    monkeypatch.setattr(downloads.importlib.util, "find_spec", lambda n: None)
    assert not downloads.installed("manim")


@pytest.mark.parametrize("cid", ["hyperframes", "remotion"])
def test_node_tool_installed_when_its_command_exists(monkeypatch, tmp_path, cid):
    monkeypatch.setattr(paths, "TOOLS", str(tmp_path))
    assert not downloads.installed(cid)
    exe = downloads.node_tool(cid)
    os.makedirs(os.path.dirname(exe))
    open(exe, "w").close()
    assert downloads.installed(cid)


def test_install_manim_pip_installs_manimgl(monkeypatch):
    calls = []
    monkeypatch.setattr(downloads.subprocess, "run", _fake_run(calls))
    downloads.install("manim")
    assert calls == [[sys.executable, "-m", "pip", "install", "manimgl", "setuptools<81", "audioop-lts; python_version>='3.13'"]]  # pkg_resources; pydub needs audioop


def test_install_hyperframes_npm_installs_into_tools(monkeypatch, tmp_path):
    calls = []
    monkeypatch.setattr(paths, "TOOLS", str(tmp_path))
    monkeypatch.setattr(downloads.shutil, "which", lambda n: "C:/node/npm.cmd" if n == "npm" else None)
    monkeypatch.setattr(downloads.subprocess, "run", _fake_run(calls))
    downloads.install("hyperframes")
    assert calls == [["C:/node/npm.cmd", "install", "--prefix", os.path.join(str(tmp_path), "hyperframes"), "hyperframes@0.10.59"]]


def test_install_remotion_also_fetches_its_browser(monkeypatch, tmp_path):
    calls, cwds = [], []
    monkeypatch.setattr(paths, "TOOLS", str(tmp_path))
    monkeypatch.setattr(downloads.shutil, "which", lambda n: "npm.cmd" if n == "npm" else None)
    monkeypatch.setattr(downloads.subprocess, "run", lambda cmd, **kw: calls.append(cmd) or cwds.append(kw.get("cwd"))
                        or types.SimpleNamespace(returncode=0, stdout="", stderr=""))
    downloads.install("remotion")
    # run from its own folder, so the browser lands in tools/remotion/node_modules/.remotion, not ClipCrop's folder
    assert cwds[1] == os.path.join(str(tmp_path), "remotion")
    assert calls[0][:4] == ["npm.cmd", "install", "--prefix", os.path.join(str(tmp_path), "remotion")]
    assert "@remotion/cli" in calls[0]
    assert calls[1] == [downloads.node_tool("remotion"), "browser", "ensure"]


def test_node_tools_need_node(monkeypatch):
    monkeypatch.setattr(downloads.shutil, "which", lambda n: None)
    with pytest.raises(RuntimeError, match="Node.js"):
        downloads.install("hyperframes")


def test_failed_install_shows_the_tool_output(monkeypatch):
    monkeypatch.setattr(downloads.subprocess, "run", _fake_run([], code=1, err="No matching distribution"))
    with pytest.raises(RuntimeError, match="No matching distribution"):
        downloads.install("manim")


def test_extra_tools_are_listed():
    ids = [c["id"] for c in downloads.COMPONENTS]
    for cid in ("rapier", "librosa", "opuscar", "pixelfx", "shotcraft"):
        assert cid in ids
    assert next(c for c in downloads.COMPONENTS if c["id"] == "rapier")["needs"] == "remotion"


def test_install_librosa_pip_installs_it(monkeypatch):
    calls = []
    monkeypatch.setattr(downloads.subprocess, "run", _fake_run(calls))
    downloads.install("librosa")
    assert calls == [[sys.executable, "-m", "pip", "install", "librosa"]]


def test_install_rapier_adds_3d_packages_to_remotion(monkeypatch, tmp_path):
    calls = []
    monkeypatch.setattr(paths, "TOOLS", str(tmp_path))
    monkeypatch.setattr(downloads.shutil, "which", lambda n: "npm.cmd" if n == "npm" else None)
    monkeypatch.setattr(downloads.subprocess, "run", _fake_run(calls))
    downloads.install("rapier")
    assert calls[0][:4] == ["npm.cmd", "install", "--prefix", os.path.join(str(tmp_path), "remotion")]
    assert "@react-three/rapier" in calls[0] and "@remotion/three" in calls[0]


def test_install_repo_unpacks_github_zip_into_tools(monkeypatch, tmp_path):
    import zipfile
    monkeypatch.setattr(paths, "TOOLS", str(tmp_path / "tools"))
    monkeypatch.setattr(paths, "CACHE", str(tmp_path / "cache"))
    got = {}

    def fake_download(url, dest, progress, label, part=(0, 1)):
        got["url"] = url
        with zipfile.ZipFile(dest, "w") as z:
            z.writestr("pixelfx-main/README.md", "hi")
            z.writestr("pixelfx-main/skills/a/SKILL.md", "skill")

    monkeypatch.setattr(downloads, "_download", fake_download)
    assert not downloads.installed("pixelfx")
    downloads.install("pixelfx")
    assert got["url"] == "https://codeload.github.com/patch-gg/pixelfx/zip/refs/heads/main"
    assert open(tmp_path / "tools" / "pixelfx" / "skills" / "a" / "SKILL.md").read() == "skill"
    assert downloads.installed("pixelfx")


def test_more_ai_skill_repos_are_listed_with_their_branch():
    for cid in ("ghosteditor", "motionskills", "threejsskills", "cinetic", "motionmaxxing"):
        assert downloads.installed(cid) in (True, False)
        assert any(c["id"] == cid for c in downloads.COMPONENTS)
    assert downloads.REPOS["motionskills"] == ("iart-ai/motion-skills", "master")


def test_ghosteditor_also_gets_its_music_and_sounds(monkeypatch, tmp_path):
    import zipfile
    monkeypatch.setattr(paths, "TOOLS", str(tmp_path / "tools"))
    monkeypatch.setattr(paths, "CACHE", str(tmp_path / "cache"))

    def fake_download(url, dest, progress, label, part=(0, 1)):
        with zipfile.ZipFile(dest, "w") as z:
            z.writestr("ghost-editor-main/README.md", "x")
    calls = []
    monkeypatch.setattr(downloads, "_download", fake_download)
    monkeypatch.setattr(downloads.subprocess, "run", _fake_run(calls, code=1, err="no internet"))
    downloads.install("ghosteditor")  # sounds failing must not lose the library
    assert (tmp_path / "tools" / "ghosteditor" / "README.md").exists()
    assert [c[-1] for c in calls] == ["--music-only", "--sfx-only"]


def test_a_library_cannot_write_outside_its_own_folder(monkeypatch, tmp_path):
    import zipfile
    monkeypatch.setattr(paths, "TOOLS", str(tmp_path / "tools"))
    monkeypatch.setattr(paths, "CACHE", str(tmp_path / "cache"))

    def fake_download(url, dest, progress, label, part=(0, 1)):
        with zipfile.ZipFile(dest, "w") as z:
            for name in ("README.md", "../../up.txt", "..\\..\\up2.txt", "a/../../../up3.txt"):
                z.writestr("pixelfx-main/" + name, "x")

    monkeypatch.setattr(downloads, "_download", fake_download)
    downloads.install("pixelfx")
    mine = tmp_path / "tools" / "pixelfx"
    assert (mine / "README.md").exists()
    assert not [p for p in tmp_path.rglob("up*.txt") if mine not in p.parents]
