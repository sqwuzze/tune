"""Тесты tune: волна, совпадение имён, локальные пути, M3U, статистика, обход cachefile.

Запуск: .venv/bin/python -m pytest tests/ -q
Переменные окружения выставляются до импорта tune — он читает их на уровне модуля.
"""
import os
import sys
import json
import tempfile
import threading
import urllib.error
import urllib.parse
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

_MUSIC = Path(tempfile.mkdtemp(prefix="tune-test-music-"))
_CONFIG = Path(tempfile.mkdtemp(prefix="tune-test-config-"))
os.environ["TUNE_MUSIC"] = str(_MUSIC)
os.environ["TUNE_CONFIG"] = str(_CONFIG)

import tune  # noqa: E402


@pytest.fixture(scope="module")
def server():
    """Локальный сервер tune на случайном порту."""
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), tune.Handler)
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    yield f"http://127.0.0.1:{httpd.server_address[1]}"
    httpd.shutdown()


# ---------- волна ----------

def test_wave_keys_exact_and_loose():
    a = tune._wave_keys({"artist": "Band", "title": "Song (Official Video)"})
    b = tune._wave_keys({"artist": "Band", "title": "song"})
    assert a[1] == b[1] == "band|song"        # мягкие ключи совпадают — трек тот же
    assert a[0] != b[0]                       # точные различаются


def test_dedupe_wave_removes_dupes_and_likes():
    tracks = [
        {"id": "1", "type": "yt", "title": "Song", "artist": "A"},
        {"id": "1", "type": "yt", "title": "Song", "artist": "A"},                        # точный дубль
        {"id": "2", "type": "sc", "title": "Song (Official Video)", "artist": "A"},       # дубль по мягкому ключу
        {"id": "3", "type": "ym", "title": "Other", "artist": "B"},
        {"id": "4", "type": "yt", "title": "Liked One", "artist": "A"},
    ]
    out = tune.dedupe_wave(tracks, liked_ids={("yt", "4")}, liked_keys=set())
    assert [t["id"] for t in out] == ["1", "3"]


def test_dedupe_wave_by_liked_keys():
    liked = {"artist": "A", "title": "Song"}
    tracks = [
        {"id": "1", "type": "yt", "title": "Song (Official Video)", "artist": "A"},
        {"id": "3", "type": "ym", "title": "Other", "artist": "B"},
    ]
    out = tune.dedupe_wave(tracks, liked_ids=set(), liked_keys=set(tune._wave_keys(liked)))
    assert [t["id"] for t in out] == ["3"]


def test_seed_ids_freshness():
    likes = [
        {"id": "old", "type": "yt", "likedAt": 1},
        {"id": "new", "type": "yt", "likedAt": 5},
        {"id": "sc", "type": "sc", "likedAt": 9},
    ]
    assert tune._seed_ids(likes, "yt") == ["new", "old"]     # свежие первыми
    assert tune._seed_ids(likes, "sc") == ["sc"]


def test_spread_artists_cap():
    tracks = [{"artist": "A", "title": str(i)} for i in range(4)] + [{"artist": "B", "title": "x"}]
    out = tune._spread_artists(tracks, per_artist=2)
    assert len(out) == 3
    assert sum(1 for t in out if t["artist"] == "A") == 2


# ---------- совпадение имён ----------

def test_name_score():
    assert tune._name_score("Radiohead", "Radiohead") == 100
    assert tune._name_score("Radio Head", "radiohead") == 100      # нормализация
    assert tune._name_score("The Beatles", "Beatles") >= 80       # вхождение
    assert tune._name_score("Radiohead", "Thom Yorke") == 0
    assert tune._name_score("", "x") == 0


# ---------- локальные файлы ----------

def test_safe_local_path():
    inside = _MUSIC / "inside.mp3"
    inside.write_bytes(b"x")
    assert tune.safe_local_path(str(inside)) == inside
    assert tune.safe_local_path("/etc/passwd") is None                       # вне музыки
    assert tune.safe_local_path(str(_MUSIC / ".." / ".." / "etc" / "passwd")) is None   # обход
    assert tune.safe_local_path(str(_MUSIC / "missing.mp3")) is None         # нет файла


def test_cachefile_traversal(server):
    tune.SC_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    good = tune.SC_CACHE_DIR / "good.mp3"
    good.write_bytes(b"fake audio")
    secret = _CONFIG / "secret.txt"
    secret.write_text("секрет")

    r = urllib.request.urlopen(server + "/api/cachefile?f=" + urllib.parse.quote(str(good)), timeout=5)
    assert r.status == 200 and r.read() == b"fake audio"

    # ../../ в запросе → basename остаётся «secret.txt» → в кэше такого нет → 404
    req = urllib.request.Request(server + "/api/cachefile?f=" + urllib.parse.quote("../../secret.txt"))
    try:
        urllib.request.urlopen(req, timeout=5)
        assert False, "обход cachefile сработал!"
    except urllib.error.HTTPError as e:
        assert e.code == 404


def test_cachefile_range_requests(server):
    tune.SC_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    (tune.SC_CACHE_DIR / "range.mp3").write_bytes(b"0123456789")

    def get(rng):
        req = urllib.request.Request(server + "/api/cachefile?f=range.mp3", headers={"Range": rng})
        return urllib.request.urlopen(req, timeout=5)

    r = get("bytes=2-5")
    assert r.status == 206 and r.read() == b"2345"
    r = get("bytes=-4")                       # suffix-range: последние 4 байта
    assert r.status == 206 and r.read() == b"6789"
    try:
        get("bytes=99-100")                   # за пределами файла → 416, а не отрицательный Content-Length
        assert False, "ожидался 416"
    except urllib.error.HTTPError as e:
        assert e.code == 416


# ---------- M3U ----------

def test_m3u_roundtrip():
    pl = {"name": "тест", "tracks": [
        {"artist": "A", "title": "B", "duration": 42, "url": "https://soundcloud.com/a/b", "type": "sc"},
        {"title": "No URL", "type": "ym"},
    ]}
    text = tune.playlist_to_m3u(pl)
    assert "#EXTM3U" in text
    assert "#EXTINF:42,A - B" in text
    assert "https://soundcloud.com/a/b" in text
    assert "пропущен" in text                              # трек без ссылки помечен
    parsed = tune.parse_m3u(text)
    assert len(parsed) == 1
    assert parsed[0]["url"] == "https://soundcloud.com/a/b"
    assert parsed[0]["duration"] == 42
    assert parsed[0]["durText"] == "0:42"
    assert parsed[0]["title"] == "B" and parsed[0]["artist"] == "A"
    assert parsed[0]["type"] == "sc"


def test_parse_m3u_ignores_comments_and_blanks():
    text = "#EXTM3U\n# коммент\n\n#EXTINF:-1,x\nhttps://soundcloud.com/x/y\n"
    parsed = tune.parse_m3u(text)
    assert len(parsed) == 1 and parsed[0]["duration"] is None


# ---------- статистика ----------

def test_history_no_cross_platform_id_collision():
    """Числовые id SoundCloud и Яндекса могут совпадать — история не должна их схлопывать."""
    tune.add_history([{"id": "12345678", "type": "ym", "title": "YM track"}])
    tune.add_history([{"id": "12345678", "type": "sc", "title": "SC track"}])
    h = tune.load_history()
    assert len(h) == 2
    assert {t["title"] for t in h} == {"YM track", "SC track"}


def test_plays_stats():
    tune.bump_plays([{"id": "stats1", "type": "yt", "title": "St", "artist": "AAA", "url": "u"}])
    tune.bump_plays([{"id": "stats1", "type": "yt", "title": "St", "artist": "AAA", "url": "u"}])
    top = tune.top_plays("all")
    row = next(r for r in top["tracks"] if r["key"] == "yt:stats1")
    assert row["n"] == 2
    assert top["artists"][0]["artist"] == "AAA"
    week = tune.top_plays("week")
    assert any(r["key"] == "yt:stats1" for r in week["tracks"])


def test_lyrics_cache_no_network(monkeypatch):
    calls = []
    monkeypatch.setattr(tune, "_lrclib", lambda title, artist, dur: calls.append(title))
    r1 = tune.get_lyrics({"id": "cache1", "type": "yt", "title": "T", "artist": "A"})
    r2 = tune.get_lyrics({"id": "cache1", "type": "yt", "title": "T", "artist": "A"})
    assert r1 is None and r2 is None
    assert len(calls) == 1                              # повторный запрос — из кэша


def test_new_releases_without_token():
    assert tune.new_releases() == []                    # без входа в Яндекс — пустой список


# ---------- Яндекс: вход/выход ----------

def test_ym_logout(server):
    tune.YM_TOKEN_FILE.write_text(json.dumps({"token": "fake", "account": {"login": "u"}}))
    tune._ym["client"] = object()                       # «закэшенный» клиент
    r = json.loads(urllib.request.urlopen(
        urllib.request.Request(server + "/api/ym/logout", method="POST"), timeout=5).read())
    assert r == {"authed": False, "account": None}
    assert not tune.YM_TOKEN_FILE.exists()              # токен стёрт
    assert tune._ym["client"] is None                   # клиент сброшен


def test_ym_account_from_token_file():
    tune.YM_TOKEN_FILE.write_text(json.dumps({"token": "t", "account": {"login": "user1", "name": "User"}}))
    assert tune.ym_account() == {"login": "user1", "name": "User"}
    tune.YM_TOKEN_FILE.unlink()


# ---------- валидация запросов ----------

def test_resolve_rejects_non_http_urls(server):
    for bad in ("file:///etc/passwd", "ftp://example.com/x"):
        req = urllib.request.Request(server + "/api/resolve?v=" + urllib.parse.quote(bad))
        try:
            urllib.request.urlopen(req, timeout=5)
            assert False, f"принял ссылку со схемой {bad}"
        except urllib.error.HTTPError as e:
            assert e.code == 400
    req = urllib.request.Request(server + "/api/import?url=" + urllib.parse.quote("file:///etc/passwd"))
    try:
        urllib.request.urlopen(req, timeout=5)
        assert False, "import принял не-http ссылку"
    except urllib.error.HTTPError as e:
        assert e.code == 400
