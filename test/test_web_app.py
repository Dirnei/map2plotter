"""Tests for the web UI backend (fake CLI scripts, no network access)."""

import json
import os
import sys
import textwrap
import time

import pytest
from fastapi.testclient import TestClient

from map2plotter import web

THEME = {"name": "Noir", "description": "Dark", "bg": "#000000", "text": "#FFFFFF", "gradient_color": "#111111"}
PARIS = {"city": "Paris", "country": "France"}


@pytest.fixture
def env(tmp_path, monkeypatch):
    """Point the app at temporary posters/themes/work directories and a fake CLI."""
    posters = tmp_path / "posters"
    themes = tmp_path / "themes"
    posters.mkdir()
    themes.mkdir()
    (themes / "noir.json").write_text(json.dumps(THEME), encoding="utf-8")
    (themes / "terracotta.json").write_text(
        json.dumps({"name": "Terracotta", "description": "Warm", "bg": "#F5EDE4", "water": "#A8C4C4"}),
        encoding="utf-8",
    )
    monkeypatch.setattr(web, "POSTERS_DIR", posters)
    monkeypatch.setattr(web, "THEMES_DIR", themes)
    monkeypatch.setattr(web, "WORK_DIR", tmp_path / "work")
    monkeypatch.setattr(web, "CURRENT_JOB", None)
    monkeypatch.setattr(web, "_START_LOCK", None)

    def fake_cli(body):
        script = tmp_path / "fake_cli.py"
        script.write_text(
            f"import sys, time, pathlib\nPOSTERS = pathlib.Path({str(posters)!r})\n"
            "OUT = pathlib.Path(sys.argv[sys.argv.index('--output') + 1]) if '--output' in sys.argv else None\n"
            + textwrap.dedent(body),
            encoding="utf-8",
        )
        monkeypatch.setattr(web, "CLI_COMMAND", [sys.executable, "-u", str(script)])

    with TestClient(web.app) as client:
        yield client, posters, fake_cli


SUCCESS = """
print("args:", " ".join(sys.argv[1:]))
print("Downloading street network")
sys.stdout.write("Fetching 50%|#####\\rFetching 100%|##########\\n")
print("✓ Done")
if OUT:
    OUT.write_bytes(b"preview " + " ".join(sys.argv[1:]).encode())
else:
    (POSTERS / "paris_noir_1.svg").write_text("<svg/>")
"""

FAILURE = """
print("✗ Error: something broke")
sys.exit(1)
"""

NOT_CACHED = """
print("✗ Error: Map data for this area is not cached; run without --cache-only to download it")
sys.exit(1)
"""

SLOW = """
print("started", flush=True)
time.sleep(30)
"""


def run_to_end(client, job_id):
    """Read the SSE stream until the final status event; return (lines, status)."""
    lines, status = [], None
    with client.stream("GET", f"/api/jobs/{job_id}/events") as res:
        for raw in res.iter_lines():
            if not raw.startswith("data: "):
                continue
            msg = json.loads(raw[6:])
            if msg["type"] == "line":
                lines.append(msg["text"])
            else:
                status = msg
                break
    return lines, status


def wait_for_output(timeout=10):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if web.CURRENT_JOB and web.CURRENT_JOB.lines:
            return
        time.sleep(0.05)
    raise AssertionError("no output from job")


def load_paris(client, fake_cli, **extra):
    fake_cli(SUCCESS)
    job = client.post("/api/load", json={**PARIS, **extra}).json()
    lines, status = run_to_end(client, job["id"])
    assert status["status"] == "succeeded", lines
    return job, status


# --- Themes and validation --------------------------------------------------


def test_themes_listed(env):
    client, _, _ = env
    themes = client.get("/api/themes").json()
    assert [t["id"] for t in themes] == ["noir", "terracotta"]
    assert themes[0]["name"] == "Noir"
    assert themes[0]["colors"] == {"bg": "#000000", "text": "#FFFFFF"}  # colours only


def test_missing_city_rejected(env):
    client, _, _ = env
    res = client.post("/api/load", json={"country": "France"})
    assert res.status_code == 422
    assert "city" in res.json()["errors"]
    assert web.CURRENT_JOB is None


@pytest.mark.parametrize("data, field", [
    ({"latitude": "48.8"}, "longitude"),
    ({"latitude": "abc", "longitude": "2.3"}, "latitude"),
    ({"distance": 0}, "distance"),
    ({"width": 0}, "width"),
    ({"theme": "missing"}, "theme"),
    ({"overpass_url": "not a url"}, "overpass_url"),
])
def test_location_validation(env, data, field):
    client, _, _ = env
    res = client.post("/api/load", json={**PARIS, **data})
    assert res.status_code == 422
    assert field in res.json()["errors"]


@pytest.mark.parametrize("data, field", [
    ({"pen_width": 0.5, "hatch_spacing": 0.2}, "hatch_spacing"),
    ({"pen_width": 0.5, "water_spacing": 0.3}, "water_spacing"),
    ({"pen_width": 0.5, "parks_spacing": 0.3}, "parks_spacing"),
    ({"water_fill": "spiral"}, "water_fill"),
    ({"theme": "missing"}, "theme"),
    ({"edits": {"hidden_layers": ["buildings"]}}, "edits"),
    ({"colors": {"buildings": "#000000"}}, "colors"),
    ({"colors": {"water": "blue"}}, "colors"),
    ({"colors": {"gradient_color": "#000000"}}, "colors"),
])
def test_customize_validation(env, data, field):
    _, errors = web.validate_customize(data)
    assert field in errors


def test_unknown_theme_allowed_with_all_themes(env):
    _, errors = web.validate_customize({"theme": "x", "all_themes": True})
    assert not errors


def test_any_positive_size_accepted(env):
    loc, errors = web.validate_location({**PARIS, "width": 841, "height": 1189})
    assert not errors and (loc.width, loc.height) == (841, 1189)
    _, errors = web.validate_location({**PARIS, "width": 0})
    assert "width" in errors


def test_old_print_fields_ignored(env):
    loc, errors = web.validate_location({**PARIS, "mode": "print"})
    assert not errors and "mode" not in loc.model_dump()
    custom, errors = web.validate_customize({"format": "png", "dpi": 300, "font_family": "Noto Sans JP"})
    assert not errors
    args = web.customize_args(custom)
    assert not {"--format", "--dpi", "--font-family"} & set(args)


def test_load_and_preview_are_full_size_svgs(env):
    client, _, fake_cli = env
    job, status = load_paris(client, fake_cli, mode="print", width=600, height=900)  # old field ignored
    assert "--format" not in job["command"] and "--dpi" not in job["command"]
    assert "--width 600 --height 900" in job["command"]
    assert status["preview"]["type"] == "svg"
    job = client.post("/api/preview", json={"format": "png", "theme": "noir"}).json()
    _, status = run_to_end(client, job["id"])
    assert status["status"] == "succeeded" and status["preview"]["type"] == "svg"
    assert "--format" not in job["command"] and "--width 600 --height 900" in job["command"]


# --- Command building --------------------------------------------------------


def _loc(**kwargs):
    return web.LocationConfig(**{**PARIS, **kwargs})


def _custom(**kwargs):
    return web.CustomizeConfig(**kwargs)


def test_export_args_basic():
    args = web.location_args(_loc(distance=10000)) + web.customize_args(_custom(theme="noir"))
    assert args == [
        "--city", "Paris", "--country", "France", "--distance", "10000", "--width", "300", "--height", "400",
        "--overpass-url", "auto", "--theme", "noir", "--pen-width", "0.3",
    ]
    assert web.display_command(args).startswith("map2plotter --city Paris")


def test_args_plotter_and_optional_fields():
    args = web.location_args(_loc(latitude="40.7", longitude="-73.9", width=841, height=1189))
    args += web.customize_args(_custom(
        pen_width=0.5, hatch_spacing=1, display_city="東京", all_themes=True,
        water_fill="concentric", water_spacing=1, water_outline=True,
    ))
    assert "--all-themes" in args and "--theme" not in args
    assert "--longitude=-73.9" in args
    assert args[args.index("--display-city") + 1] == "東京"
    assert args[args.index("--width") + 1] == "841" and args[args.index("--height") + 1] == "1189"
    assert args[args.index("--pen-width"):] == [
        "--pen-width", "0.5", "--hatch-spacing", "1", "--water-spacing", "1",
        "--water-fill", "concentric", "--water-outline",
    ]


def test_no_shell_interpretation():
    args = web.location_args(_loc(city="Paris; rm -rf /"))
    assert args[:2] == ["--city", "Paris; rm -rf /"]


# --- Load, preview, export ------------------------------------------------------


def test_load_streams_and_renders_preview(env):
    client, posters, fake_cli = env
    assert client.get("/api/session").json()["loaded"] is False
    job, status = load_paris(client, fake_cli)
    assert job["kind"] == "load"
    assert "--output" in job["command"] and "rendering.svg" in job["command"]
    assert "--cache-only" not in job["command"]
    assert status["preview"]["type"] == "svg"

    session = client.get("/api/session").json()
    assert session["loaded"] and session["location"]["city"] == "Paris"
    res = client.get("/api/preview")
    assert res.status_code == 200 and res.content.startswith(b"preview ")
    assert list(posters.iterdir()) == []  # previews stay out of posters/


def test_load_streams_output(env):
    client, _, fake_cli = env
    fake_cli(SUCCESS)
    job = client.post("/api/load", json=PARIS).json()
    lines, status = run_to_end(client, job["id"])
    assert "Downloading street network" in lines
    assert "Fetching 100%|##########" in lines  # \r-separated progress updates become lines
    replay, _ = run_to_end(client, job["id"])
    assert replay == lines


def test_failed_load_keeps_output_and_stays_locked(env):
    client, _, fake_cli = env
    fake_cli(FAILURE)
    job = client.post("/api/load", json=PARIS).json()
    lines, status = run_to_end(client, job["id"])
    assert status["status"] == "failed" and status["returncode"] == 1
    assert "✗ Error: something broke" in lines
    assert client.get("/api/session").json()["loaded"] is False
    assert client.post("/api/preview", json={}).status_code == 409


def test_preview_before_load_rejected(env):
    client, _, _ = env
    res = client.post("/api/preview", json={"theme": "noir"})
    assert res.status_code == 409
    assert "Load the map" in res.json()["detail"]
    assert client.post("/api/export", json={}).status_code == 409


def test_preview_uses_cache_only_and_edits(env):
    client, _, fake_cli = env
    load_paris(client, fake_cli)
    edits = {"erase": [[[1, 1], [5, 1], [5, 5]]]}
    job = client.post("/api/preview", json={"theme": "noir", "edits": edits}).json()
    _, status = run_to_end(client, job["id"])
    assert status["status"] == "succeeded"
    args = web.CURRENT_JOB.args
    assert "--cache-only" in args and "--output" in args and "--edits" in args
    assert args[args.index("--theme") + 1] == "noir"
    saved = json.loads(open(args[args.index("--edits") + 1], encoding="utf-8").read())
    assert saved["erase"] == edits["erase"]
    assert status["preview"]["url"] != job["preview"]["url"]  # new version


def test_plotter_preview_is_svg(env):
    client, _, fake_cli = env
    load_paris(client, fake_cli)
    job = client.post("/api/preview", json={"water_outline": True}).json()
    _, status = run_to_end(client, job["id"])
    assert status["preview"]["type"] == "svg"
    args = web.CURRENT_JOB.args
    assert "--water-outline" in args and "--dpi" not in args
    assert client.get("/api/preview").headers["content-type"].startswith("image/svg+xml")


def test_empty_edits_not_passed(env):
    client, _, fake_cli = env
    load_paris(client, fake_cli)
    job = client.post("/api/preview", json={"edits": {}}).json()
    run_to_end(client, job["id"])
    assert "--edits" not in web.CURRENT_JOB.args


def test_not_cached_preview_reported(env):
    client, _, fake_cli = env
    load_paris(client, fake_cli)
    fake_cli(NOT_CACHED)
    job = client.post("/api/preview", json={}).json()
    _, status = run_to_end(client, job["id"])
    assert status["status"] == "failed" and status["not_cached"] is True
    assert client.get("/api/preview").status_code == 200  # last good preview kept


def test_export_writes_poster(env):
    client, posters, fake_cli = env
    load_paris(client, fake_cli, distance=10000)
    job = client.post("/api/export", json={"theme": "noir"}).json()
    lines, status = run_to_end(client, job["id"])
    assert status["status"] == "succeeded"
    assert status["files"] == ["paris_noir_1.svg"]
    for part in ["--city Paris", "--country France", "--theme noir", "--distance 10000",
                 "--cache-only", "--width 300", "--height 400", "--pen-width 0.3"]:
        assert part in job["command"]
    assert "--output" not in job["command"] and "--format" not in job["command"]
    names = [p["name"] for p in client.get("/api/posters").json()]
    assert names == ["paris_noir_1.svg"]


def test_standard_style_in_preview_and_export(env):
    client, _, fake_cli = env
    load_paris(client, fake_cli)
    preview = client.post("/api/preview", json={"theme": "noir", "style": "standard"}).json()
    run_to_end(client, preview["id"])
    assert "--style standard" in preview["command"]
    job = client.post("/api/export", json={"theme": "noir", "style": "standard"}).json()
    run_to_end(client, job["id"])
    assert "--style standard" in job["command"]
    load = client.post("/api/load", json={"city": "Paris", "country": "France", "style": "standard"}).json()
    run_to_end(client, load["id"])
    assert "--style standard" in load["command"]
    plain = client.post("/api/export", json={"theme": "noir"}).json()
    run_to_end(client, plain["id"])
    assert "--style" not in plain["command"] and "--pdf" not in plain["command"]
    pdf = client.post("/api/export", json={"theme": "noir", "style": "standard", "pdf": True}).json()
    run_to_end(client, pdf["id"])
    assert "--style standard" in pdf["command"] and "--pdf" in pdf["command"]
    assert "--bleed" not in pdf["command"]  # The 3 mm default
    pdf = client.post("/api/export", json={"theme": "noir", "style": "standard", "pdf": True, "bleed": 5}).json()
    run_to_end(client, pdf["id"])
    assert "--bleed 5" in pdf["command"]
    preview = client.post("/api/preview", json={"theme": "noir", "style": "standard", "bleed": 5}).json()
    run_to_end(client, preview["id"])
    assert "--bleed" not in preview["command"] and "--pdf" not in preview["command"]
    res = client.post("/api/export", json={"theme": "noir", "pdf": True})
    assert res.status_code == 422 and "pdf" in res.json()["errors"]
    assert client.post("/api/export", json={"style": "raster"}).status_code == 422
    # Fill settings are greyed out in standard mode: neither checked nor passed on
    fills = {"theme": "noir", "pen_width": 1, "water_spacing": 0.5, "water_fill": "concentric", "water_outline": True}
    assert client.post("/api/export", json={**fills}).status_code == 422
    job = client.post("/api/export", json={**fills, "style": "standard"}).json()
    run_to_end(client, job["id"])
    assert "--water" not in job["command"] and "--pen-width 1" in job["command"]


def test_newer_preview_replaces_running_preview(env):
    client, _, fake_cli = env
    load_paris(client, fake_cli)
    fake_cli(SLOW)
    first = client.post("/api/preview", json={"theme": "noir"}).json()
    wait_for_output()
    fake_cli(SUCCESS)
    second = client.post("/api/preview", json={"theme": "terracotta"}).json()
    assert second["id"] != first["id"]
    _, status = run_to_end(client, second["id"])
    assert status["status"] == "succeeded"
    assert web.CURRENT_JOB.id == second["id"]


def test_concurrent_request_rejected_then_cancel(env):
    client, _, fake_cli = env
    load_paris(client, fake_cli)
    fake_cli(SLOW)
    first = client.post("/api/export", json={}).json()
    wait_for_output()

    assert client.post("/api/export", json={}).status_code == 409
    assert client.post("/api/preview", json={}).status_code == 409
    assert client.post("/api/load", json=PARIS).status_code == 409
    assert web.CURRENT_JOB.id == first["id"]

    cancelled = client.post(f"/api/jobs/{first['id']}/cancel").json()
    assert cancelled["status"] == "cancelled"

    fake_cli(SUCCESS)
    third = client.post("/api/export", json={})
    assert third.status_code == 200
    run_to_end(client, third.json()["id"])


def test_load_cancels_running_preview(env):
    client, _, fake_cli = env
    load_paris(client, fake_cli)
    fake_cli(SLOW)
    client.post("/api/preview", json={})
    wait_for_output()
    fake_cli(SUCCESS)
    res = client.post("/api/load", json={"city": "Rome", "country": "Italy"})
    assert res.status_code == 200
    run_to_end(client, res.json()["id"])
    assert client.get("/api/session").json()["location"]["city"] == "Rome"


def test_unknown_job_404(env):
    client, _, _ = env
    assert client.get("/api/jobs/nope/events").status_code == 404
    assert client.post("/api/jobs/nope/cancel").status_code == 404


def test_layout_boxes(env):
    client, _, fake_cli = env
    load_paris(client, fake_cli, latitude="48.85", longitude="2.35")
    body = client.post("/api/layout", json={"display_city": "Lutetia"}).json()
    assert body["width"] == 300 and body["height"] == 400
    minx, miny, maxx, maxy = body["boxes"]["city"]
    assert minx < 150 < maxx and 300 < miny < maxy < 400
    assert set(body["boxes"]) >= {"city", "country", "coords", "divider"}


# --- Posters -----------------------------------------------------------------


def test_history_newest_first(env):
    client, posters, _ = env
    now = time.time()
    for i, name in enumerate(["a.svg", "b.svg", "c.svg"]):
        path = posters / name
        path.write_bytes(b"x" * (i + 1))
        os.utime(path, (now - 100 + i * 10, now - 100 + i * 10))
    (posters / "notes.txt").write_text("ignore")
    (posters / "old.png").write_bytes(b"x")  # from earlier versions: not listed
    (posters / "d.pdf").write_bytes(b"x")  # Standard-mode PDF
    os.utime(posters / "d.pdf", (now - 200, now - 200))
    (posters / "old").mkdir()
    (posters / "old" / "z.svg").write_bytes(b"x")
    names = [p["name"] for p in client.get("/api/posters").json()]
    assert names == ["c.svg", "b.svg", "a.svg", "d.pdf"]


def test_poster_served_inline_and_as_download(env):
    client, posters, _ = env
    (posters / "map.svg").write_text("<svg/>")
    res = client.get("/api/posters/map.svg")
    assert res.status_code == 200
    assert res.headers["content-type"].startswith("image/svg+xml")
    assert res.headers["content-disposition"].startswith("inline")
    res = client.get("/api/posters/map.svg?download=1")
    assert res.headers["content-disposition"].startswith("attachment")


@pytest.mark.parametrize(
    "name", ["../pyproject.toml", "..%2Fpyproject.toml", "..%5Cpyproject.toml", "notes.txt", "old.png", "../x.pdf"],
)
def test_unsafe_poster_names_rejected(env, name):
    client, posters, _ = env
    (posters / "notes.txt").write_text("secret")
    (posters / "old.png").write_bytes(b"x")
    (posters / "old.pdf").write_bytes(b"x")
    assert client.get(f"/api/posters/{name}").status_code == 404


def test_no_preview_404(env):
    client, _, _ = env
    assert client.get("/api/preview").status_code == 404


# --- OpenStreetMap servers -----------------------------------------------------


def test_overpass_url_normalized():
    loc, errors = web.validate_location({**PARIS, "overpass_url": "https://lz4.overpass-api.de/api/interpreter"})
    assert not errors
    args = web.location_args(loc)
    assert args[args.index("--overpass-url") + 1] == "https://lz4.overpass-api.de/api"


def test_server_list_and_default(env, monkeypatch):
    client, _, _ = env
    monkeypatch.delenv("OVERPASS_URL", raising=False)
    body = client.get("/api/overpass/servers").json()
    assert body["default"] == "auto"
    assert body["servers"][0]["url"] == "https://overpass-api.de/api"
    monkeypatch.setenv("OVERPASS_URL", "https://lz4.overpass-api.de/api/interpreter")
    assert client.get("/api/overpass/servers").json()["default"] == "https://lz4.overpass-api.de/api"


def test_server_check(env, monkeypatch):
    client, _, _ = env
    seen = []

    def fake_check(urls):
        seen.extend(urls)
        return [
            {"url": u, "ok": i == 1, "ms": 100, "error": None if i == 1 else "HTTP 504"} for i, u in enumerate(urls)
        ]

    monkeypatch.setattr(web.overpass, "check_servers", fake_check)
    body = client.post("/api/overpass/check", json={"custom": "https://my.example/api/interpreter"}).json()
    assert seen[-1] == "https://my.example/api"
    assert len(body) == len(web.overpass.SERVERS) + 1
    assert body[1]["ok"] and not body[0]["ok"]
    assert client.post("/api/overpass/check", json={"custom": "nope"}).status_code == 422


def test_export_passes_only_changed_colors(env):
    client, _, fake_cli = env
    load_paris(client, fake_cli)
    base = web.theme_colors("terracotta")
    assert "gradient_color" not in base  # colours only
    colors = {"water": "#1F5FA8"}  # changed; every other pen is the theme's
    job = client.post("/api/export", json={"theme": "terracotta", "colors": colors}).json()
    run_to_end(client, job["id"])
    args = web.CURRENT_JOB.args
    assert [args[i + 1] for i, a in enumerate(args) if a == "--color"] == ["water=#1f5fa8"]
    assert "--color 'water=#1f5fa8'" in job["command"]


def test_page_credits_original_project(env):
    client, _, _ = env
    html = client.get("/").text
    assert "<title>map2plotter</title>" in html
    assert 'href="https://github.com/originalankur/maptoposter"' in html
    assert 'href="https://github.com/Dirnei/map2plotter"' in html


# --- Fonts ---------------------------------------------------------------------


def test_font_list(env):
    client, _, _ = env
    body = client.get("/api/fonts").json()
    assert body["default"] == "Roboto" and "Playfair Display" in body["fonts"]
    assert "futural" in body["line_fonts"] and body["title_fills"] == ["outline", "hatch", "solid"]


def test_font_options_in_commands(env):
    client, _, fake_cli = env
    load_paris(client, fake_cli)
    default = client.post("/api/preview", json={"theme": "noir"}).json()
    run_to_end(client, default["id"])
    for flag in ("--font", "--line-font", "--title-fill"):
        assert flag not in default["command"]
    text = {"theme": "noir", "font": "playfair display", "line_font": "rowmans", "title_fill": "solid"}
    plot = client.post("/api/export", json=text).json()
    run_to_end(client, plot["id"])
    assert "--font 'Playfair Display'" in plot["command"]
    assert "--line-font rowmans" in plot["command"] and "--title-fill solid" in plot["command"]
    std = client.post("/api/export", json={**text, "style": "standard"}).json()
    run_to_end(client, std["id"])
    assert "--font 'Playfair Display'" in std["command"]
    assert "--line-font" not in std["command"] and "--title-fill" not in std["command"]
    load = client.post("/api/load", json={"city": "Paris", "country": "France", "font": "Lora"}).json()
    run_to_end(client, load["id"])
    assert "--font Lora" in load["command"]


@pytest.mark.parametrize("field, value", [("font", "Comic"), ("line_font", "arial"), ("title_fill", "dots")])
def test_unknown_font_options_rejected(env, field, value):
    client, _, fake_cli = env
    load_paris(client, fake_cli)
    res = client.post("/api/preview", json={"theme": "noir", field: value})
    assert res.status_code == 422 and field in res.json()["errors"]


def test_layout_boxes_follow_font(env):
    client, _, fake_cli = env
    load_paris(client, fake_cli, latitude="48.85", longitude="2.35")
    roboto = client.post("/api/layout", json={}).json()["boxes"]
    playfair = client.post("/api/layout", json={"font": "Playfair Display"}).json()["boxes"]
    assert roboto["city"] != playfair["city"]
    standard = client.post("/api/layout", json={"style": "standard"}).json()["boxes"]
    assert standard["country"] != roboto["country"]  # Set in the font instead of the pen font
    assert client.post("/api/layout", json={"font": "Comic"}).status_code == 422


# --- Print: ICC profiles and safety margin --------------------------------------


@pytest.fixture
def profiles(env, tmp_path, monkeypatch):
    folder = tmp_path / "profiles"
    monkeypatch.setattr(web.paths, "PROFILES_DIR", folder)
    return folder


def test_profiles_listing_filters(profiles, rgb_profile_bytes):
    client = TestClient(web.app)
    assert client.get("/api/profiles").json() == {"profiles": []}  # No folder yet
    profiles.mkdir()
    (profiles / "srgb.icc").write_bytes(rgb_profile_bytes)
    (profiles / "notes.txt").write_text("x")
    assert client.get("/api/profiles").json() == {"profiles": []}


def test_profile_upload(profiles, cmyk_profile_path):
    client = TestClient(web.app)
    res = client.post("/api/profiles?name=shop.icc", content=cmyk_profile_path.read_bytes(),
                      headers={"content-type": "application/octet-stream"})
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["name"] == "shop.icc" and [p["name"] for p in body["profiles"]] == ["shop.icc"]
    assert body["profiles"][0]["description"]
    assert (profiles / "shop.icc").read_bytes() == cmyk_profile_path.read_bytes()
    assert not [p for p in profiles.iterdir() if p.name.endswith(".part")]


@pytest.mark.parametrize("name", ["../evil.icc", "a/b.icc", "notes.txt", ""])
def test_profile_upload_bad_name(profiles, name):
    res = TestClient(web.app).post(f"/api/profiles?name={name}", content=b"x")
    assert res.status_code in (400, 404, 422)
    assert not profiles.exists() or not any(profiles.iterdir())


def test_profile_upload_invalid_content(profiles, rgb_profile_bytes, monkeypatch):
    client = TestClient(web.app)
    assert client.post("/api/profiles?name=x.icc", content=b"not an icc").status_code == 400
    res = client.post("/api/profiles?name=srgb.icc", content=rgb_profile_bytes)
    assert res.status_code == 400 and "RGB profile" in res.json()["detail"]
    monkeypatch.setattr(web.color_management, "MAX_PROFILE_BYTES", 10)
    assert client.post("/api/profiles?name=big.icc", content=b"0" * 11).status_code == 413
    assert not profiles.exists() or not any(profiles.iterdir())


def test_print_args(profiles, cmyk_profile_path):
    profiles.mkdir()
    (profiles / "shop.icc").write_bytes(cmyk_profile_path.read_bytes())
    custom, errors = web.validate_customize(
        {"theme": "noir", "style": "standard", "pdf": True, "icc_profile": "shop.icc", "safety_margin": 5})
    assert not errors
    args = web.print_args(custom)
    assert args[:1] == ["--pdf"] and "--safety-margin" in args and args[args.index("--safety-margin") + 1] == "5"
    assert args[args.index("--icc-profile") + 1] == str((profiles / "shop.icc").resolve())
    custom, _ = web.validate_customize({"theme": "noir", "style": "standard", "pdf": True, "icc_profile": ""})
    assert web.print_args(custom) == ["--pdf"]


@pytest.mark.parametrize("data, field", [
    ({"icc_profile": "missing.icc"}, "icc_profile"),
    ({"icc_profile": "../x.icc"}, "icc_profile"),
    ({"safety_margin": -1}, "safety_margin"),
])
def test_print_options_validated(profiles, data, field):
    _, errors = web.validate_customize({"theme": "noir", "style": "standard", "pdf": True, **data})
    assert field in errors


def test_export_passes_profile_only_for_pdf(profiles, cmyk_profile_path, env):
    client, _, fake_cli = env
    load_paris(client, fake_cli)
    profiles.mkdir()
    (profiles / "shop.icc").write_bytes(cmyk_profile_path.read_bytes())
    svg = client.post("/api/export", json={"theme": "noir", "style": "standard", "icc_profile": "shop.icc"}).json()
    run_to_end(client, svg["id"])
    assert "--icc-profile" not in svg["command"]
    pdf = client.post("/api/export", json={"theme": "noir", "style": "standard", "pdf": True,
                                           "icc_profile": "shop.icc"}).json()
    run_to_end(client, pdf["id"])
    assert "--icc-profile" in pdf["command"] and "shop.icc" in pdf["command"]
    res = client.post("/api/export", json={"theme": "noir", "style": "standard", "pdf": True, "icc_profile": "nope.icc"})
    assert res.status_code == 422 and "icc_profile" in res.json()["errors"]


# --- Text knockout ------------------------------------------------------------------


def test_text_knockout_args():
    assert "--text-knockout" not in web.customize_args(_custom())
    assert "--text-knockout" not in web.customize_args(_custom(text_knockout=""))  # Blank: box
    args = web.customize_args(_custom(style="standard", text_knockout="halo"))
    assert args[args.index("--text-knockout") + 1] == "halo"
    args = web.customize_args(_custom(text_knockout="halo"))  # Plotter too
    assert args[args.index("--text-knockout") + 1] == "halo"


@pytest.mark.parametrize("data", [
    {"text_knockout": "blur"},
    {"text_knockout": "none"},  # Plotter is the default style
    {"text_knockout": "none", "style": "plotter"},
])
def test_text_knockout_validation(env, data):
    _, errors = web.validate_customize(data)
    assert "text_knockout" in errors


def test_no_knockout_allowed_in_standard(env):
    custom, errors = web.validate_customize({"text_knockout": "none", "style": "standard"})
    assert not errors
    assert "--text-knockout" in web.customize_args(custom)


def test_text_knockout_in_preview_and_load(env):
    client, _, fake_cli = env
    load_paris(client, fake_cli)
    res = client.post("/api/preview", json={"theme": "noir", "text_knockout": "none"})
    assert res.status_code == 422 and "text_knockout" in res.json()["errors"]
    job = client.post("/api/export", json={"theme": "noir", "style": "standard", "text_knockout": "halo"}).json()
    run_to_end(client, job["id"])
    assert "--text-knockout halo" in job["command"]
    res = client.post("/api/load", json={"city": "Paris", "country": "France", "text_knockout": "none"})
    assert res.status_code == 422 and "text_knockout" in res.json()["errors"]
    load = client.post("/api/load", json={"city": "Paris", "country": "France", "style": "standard",
                                          "text_knockout": "none"}).json()
    run_to_end(client, load["id"])
    assert "--text-knockout none" in load["command"]
