"""tune — лёгкий локальный плеер.

Источники: YouTube Music и SoundCloud (через yt-dlp), локальные файлы.
«Моя волна» — радио, накрученное из лайкнутых треков (RD-плейлисты).
Скробблинг: Last.fm и ListenBrainz (по желанию, ключи — в настройках).
Оффлайн: скачивание треков и плейлистов на диск (⬇ в списке треков).
Кроссфейд между треками (настраивается в «Настройках»).
Бэкенд: только стандартная библиотека.

Версия 2.0: монолитный tune.py разделён на модули по темам (config, storage,
util, net, ym, sc, yt, search, wave, stats, library, scrobble, downloads,
lyrics, artists, local, stream, server, cli). Этот файл — слой совместимости:
«import tune» по-прежнему даёт весь публичный API. Запуск: python -m tune.
"""
from .config import (__version__, AUDIO_EXTS, CACHE_TTL, CONFIG_DIR, DEFAULT_SETTINGS,
                     HOST, INDEX_HTML, APP_JS, MUSIC_DIR, PLAYER_FILE, PORT,
                     PLAYLISTS_FILE, PROJECT_ROOT, SETTINGS_FILE, STYLE_CSS,
                     URL_CACHE_FILE, URL_CACHE_TTL, SC_CACHE_DIR, _UA)          # noqa: F401
from .storage import (SEARCH_CACHE, URL_CACHE, _cache_lock, _DATA_LOCK, _load,
                      _load_url_cache, _prune_cache, _save, _save_atomic,
                      _save_url_cache, load_settings, save_settings)            # noqa: F401
from .util import (VERSION_MODS_RE, _cache_key, _http_url, _MATCH_MIN, _name_score,
                   _norm_title, _ns, _try, filter_versions, fmt_dur, is_mod_version)  # noqa: F401
from .net import (_SOCKS5_REP, YTDLP, _YT_SEM, _YTDLP_MAX_AGE_DAYS, _find_ytdlp,
                  _open_url, _proxy_url, _socks5_connect, _socks5_opener, _socks5_recv,
                  _ytdlp_cmd, _ytdlp_install_age, get_proxy, yt_dlp_age_days, ytdlp)  # noqa: F401
from .ym import (YM_TOKEN_FILE, _ym, _ym_fetch_account, _ym_token_data, _ym_track,
                 ym_account, ym_client, ym_login_start, ym_logout, ym_search, ym_similar)  # noqa: F401
from .sc import (_prune_sc_cache, _sc_cid, _sc_get, _sc_resolve, _sc_track, sc_artist,
                 sc_client_id, sc_related)                                      # noqa: F401
from .yt import (_YT_ID_RE, _entry, _yt_flat, _yt_stream, radio_from_seeds, yt_artist)  # noqa: F401
from .search import search_music                                                # noqa: F401
from .wave import (_WAVE_NOISE, _seed_ids, _spread_artists, _wave_keys, build_wave,
                   dedupe_wave, wave_more)                                      # noqa: F401
from .stats import (HISTORY_FILE, HISTORY_MAX, PLAYS_FILE, PLAYS_TS_MAX, add_history,
                    bump_plays, load_history, load_plays, play_key, top_plays)  # noqa: F401
from .library import (FAVORITES_FILE, import_playlist, load_favorites, load_likes,
                      load_playlists, parse_m3u, playlist_to_m3u, save_favorites,
                      save_likes, save_playlists, toggle_favorite)              # noqa: F401
from .scrobble import (LB_API, LFM_API, SCROBBLE_FILE, _lb_submit, _lfm, _lfm_creds,
                       _lfm_request, _lfm_sign, _load_scrobble, _save_scrobble, lb_check,
                       lfm_login_start, lfm_logout, scrobble_send, scrobble_status)  # noqa: F401
from .downloads import (DL_DIR, DL_FILE, _DL, _DL_ACTIVE, _DL_ERRORS, _DL_LOCK, _DL_QUEUE,
                        _DL_THREAD, _dl_download, _dl_thread_start, _dl_worker,
                        _load_downloads, _save_downloads, dl_delete, dl_enqueue,
                        dl_state)                                                # noqa: F401
from .lyrics import LYRICS_FILE, get_lyrics                                     # noqa: F401
from .artists import (ALBUM_CACHE, ARTIST_CACHE, _ym_artist_extras, album_info,
                      artist_profile, new_releases, ym_find_artist)             # noqa: F401
from .local import (_META_CACHE, _audio_tags, _embedded_cover, _image_mime, _read_tags,
                    local_tracks, safe_local_path)                              # noqa: F401
from .stream import resolve_audio                                               # noqa: F401
from .server import Handler, Server, _local_ip                                  # noqa: F401
from .cli import main                                                           # noqa: F401
