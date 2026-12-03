import pytest

from app.services import system_actions
from app.services.system_actions import media
from app.services.system_actions.media import PlayRequest, extract_play_request

REAL_SPOTIFY_TRACK = media.spotify_track  # sebelum conftest menggantinya dengan stub


@pytest.fixture
def opened(monkeypatch):
    """Catat apa yang dibuka, tanpa benar-benar membuka browser/pemutar."""
    calls = []
    monkeypatch.setattr(media, "_open", calls.append)
    monkeypatch.setattr(media, "find_local", lambda query, video: None)
    monkeypatch.setattr(media, "youtube_top", lambda query: ("dQw4w9WgXcQ", f"{query} (Official Video)"))
    return calls


@pytest.mark.parametrize("text, expected", [
    ("putar lagu Bohemian Rhapsody", PlayRequest("Bohemian Rhapsody", False, None)),
    ("tolong puterin lagu hati-hati di jalan dong", PlayRequest("hati-hati di jalan", False, None)),
    ("play Shape of You di spotify ya", PlayRequest("Shape of You", False, "spotify")),
    ("yuna setelin video kucing lucu di youtube", PlayRequest("kucing lucu", True, "youtube")),
    ("putar mv YOASOBI Idol", PlayRequest("YOASOBI Idol", True, None)),
    ("putar lagu dong", PlayRequest("", False, None)),
])
def test_parse_play_commands(text, expected):
    assert extract_play_request(text) == expected


@pytest.mark.parametrize("text", [
    "putar lagu apa ya yang bagus?",   # pertanyaan → biar model yang jawab
    "aku suka play game",               # tidak diawali kata perintah
    "kemarin aku putar lagu itu",
    "cara setel jam di windows",
])
def test_not_play_commands(text):
    assert extract_play_request(text) is None


def test_plays_top_youtube_result(opened):
    reply = system_actions.handle_command("putar lagu Bohemian Rhapsody")
    assert opened == ["https://www.youtube.com/watch?v=dQw4w9WgXcQ"]
    assert "Bohemian Rhapsody (Official Video)" in reply


def test_open_lagu_also_plays(opened):
    assert "Official Video" in system_actions.handle_command("buka lagu Laskar Pelangi")
    assert opened == ["https://www.youtube.com/watch?v=dQw4w9WgXcQ"]


def test_asks_for_title_when_missing(opened):
    assert "lagu atau video apa" in system_actions.handle_command("puterin lagu dong")
    assert opened == []


def test_youtube_unreachable_opens_search_page(opened, monkeypatch):
    monkeypatch.setattr(media, "youtube_top", lambda query: None)
    reply = system_actions.handle_command("play Shape of You")
    assert opened == ["https://www.youtube.com/results?search_query=Shape+of+You"]
    assert "hasil pencarian" in reply


def test_spotify_opens_search_and_is_honest(opened, monkeypatch):
    monkeypatch.setattr(media, "_uri_registered", lambda scheme: True)
    reply = system_actions.handle_command("putar Shape of You di spotify")
    assert opened == ["spotify:search:Shape%20of%20You"]
    assert "Klik" in reply  # tidak berpura-pura sudah diputar

    monkeypatch.setattr(media, "_uri_registered", lambda scheme: False)
    assert "belum terpasang" in system_actions.handle_command("putar Shape of You di spotify")


def test_local_file_wins(tmp_path, monkeypatch):
    music = tmp_path / "Music"
    (music / "Queen").mkdir(parents=True)
    song = music / "Queen" / "Queen - Bohemian Rhapsody.mp3"
    song.write_bytes(b"x")
    (music / "cover bohemian.jpg").write_bytes(b"x")
    monkeypatch.setattr(media, "known_folder", lambda name: str(music) if name == "music" else None)
    calls = []
    monkeypatch.setattr(media, "_open", calls.append)
    monkeypatch.setattr(media, "youtube_top", lambda q: pytest.fail("YouTube tidak perlu dicari"))

    # Ada file yang cocok → ditawarkan bersama YouTube, file-nya di urutan pertama
    reply = system_actions.handle_command("putar lagu bohemian rhapsody", "s1")
    assert "1. File di PC kamu: Queen - Bohemian Rhapsody.mp3\n2. YouTube" in reply
    assert calls == []
    reply = system_actions.handle_command("1", "s1")
    assert calls == [str(song)]
    assert "Queen - Bohemian Rhapsody.mp3" in reply


def test_youtube_parser_reads_first_video(monkeypatch):
    page = ('..."videoRenderer":{"videoId":"abcDEF12345","thumbnail":{},"title":{"runs":[{"text":"Judul \\"Asli\\" \\u0026 Co"}]}...'
            '"videoRenderer":{"videoId":"zzzzzzzzzzz","title":{"runs":[{"text":"Kedua"}]}')

    class Res:
        text = page

        def raise_for_status(self):
            pass

    monkeypatch.setattr(media.httpx, "get", lambda *a, **k: Res())
    assert media.youtube_top("apa saja") == ("abcDEF12345", 'Judul "Asli" & Co')


def test_play_command_in_chat_skips_the_model(monkeypatch, opened):
    from app.services import memory
    from app.services.chat import orchestrator

    monkeypatch.setattr(orchestrator, "stream_reply", lambda *a, **k: pytest.fail("model tidak boleh dipanggil"))
    out = "".join(orchestrator.chat_stream("putar lagu Bohemian Rhapsody", "chat", "s-media"))
    assert "Aku putar" in out
    assert [m["role"] for m in memory.get_history("s-media", limit=10)] == ["user", "assistant"]


# ---------------------------------------------------------------- "putar di mana?"
@pytest.fixture
def music_apps(opened, monkeypatch):
    monkeypatch.setattr(media, "_uri_registered", lambda scheme: scheme in {"spotify", "musics"})
    return opened


def test_asks_where_to_play_when_no_app_named(music_apps):
    reply = system_actions.handle_command("setel lagu Bohemian Rhapsody", "s1")
    assert reply.startswith('Mau aku putar "Bohemian Rhapsody" di mana, Revs?')
    assert "1. Spotify\n2. Apple Music\n3. YouTube" in reply
    assert music_apps == []  # belum ada yang diputar

    reply = system_actions.handle_command("apple music aja", "s1")
    assert music_apps == ["musics://music.apple.com/search?term=Bohemian%20Rhapsody"]
    assert "Apple Music aku buka di pencarian" in reply and "Klik lagunya" in reply


@pytest.mark.parametrize("answer, opened_url", [
    ("1", "spotify:search:Shape%20of%20You"),
    ("di spotify", "spotify:search:Shape%20of%20You"),
    ("yang apple", "musics://music.apple.com/search?term=Shape%20of%20You"),
    ("yt aja", "https://www.youtube.com/watch?v=dQw4w9WgXcQ"),
    ("ketiga", "https://www.youtube.com/watch?v=dQw4w9WgXcQ"),
])
def test_where_to_play_answers(music_apps, answer, opened_url):
    system_actions.handle_command("puterin Shape of You dong", "s1")
    system_actions.handle_command(answer, "s1")
    assert music_apps == [opened_url]


def test_no_question_when_place_is_named_or_video(music_apps):
    system_actions.handle_command("putar Shape of You di apple music", "s1")
    system_actions.handle_command("putar Shape of You di spotify", "s1")
    system_actions.handle_command("putar video Shape of You", "s1")  # video → YouTube
    assert music_apps == [
        "musics://music.apple.com/search?term=Shape%20of%20You",
        "spotify:search:Shape%20of%20You",
        "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
    ]


def test_cancel_where_to_play(music_apps):
    system_actions.handle_command("buka lagu Laskar Pelangi", "s1")
    assert system_actions.handle_command("gak jadi", "s1") == "Oke, nggak jadi aku putar."
    assert music_apps == []


def test_parse_apple_music_source():
    assert extract_play_request("play Idol di apple music ya") == PlayRequest("Idol", False, "applemusic")
    assert extract_play_request("putar lagu Idol lewat itunes") == PlayRequest("Idol", False, "applemusic")


# ---------------------------------------------------------------- lagu persis di Spotify / Apple Music
def test_spotify_plays_the_exact_track(music_apps, monkeypatch):
    monkeypatch.setattr(media, "spotify_track", lambda q: ("5Told0PzDeSU8ebqqWcheA", "Risk It All - Bruno Mars"))
    reply = system_actions.handle_command("putar lagu Risk It All di spotify", "s1")
    assert music_apps == ["spotify:track:5Told0PzDeSU8ebqqWcheA"]
    assert reply == 'Aku putar "Risk It All - Bruno Mars" di Spotify, Revs.'


APPLE_LINK = "musics://music.apple.com/id/album/risk-it-all/1866732792?i=1866732797"


def test_apple_music_plays_the_song(music_apps, monkeypatch):
    monkeypatch.setattr(media, "apple_song", lambda q: (APPLE_LINK, "Risk It All - Bruno Mars", "Risk It All"))
    pressed = []
    monkeypatch.setattr(media.apple_music, "play_track", lambda title: pressed.append(title) or True)
    reply = system_actions.handle_command("putar lagu Risk It All di apple music", "s1")
    assert music_apps == [APPLE_LINK]
    assert pressed == ["Risk It All"]  # baris lagu dicari pakai judulnya saja, tanpa nama penyanyi
    assert reply == 'Aku putar "Risk It All - Bruno Mars" di Apple Music, Revs.'


def test_apple_music_falls_back_to_clicking_play(music_apps, monkeypatch):
    monkeypatch.setattr(media, "apple_song", lambda q: (APPLE_LINK, "Risk It All - Bruno Mars", "Risk It All"))
    reply = system_actions.handle_command("putar lagu Risk It All di apple music", "s1")
    assert music_apps == [APPLE_LINK]
    assert '"Risk It All - Bruno Mars"' in reply and "klik play" in reply  # jujur kalau gagal menekan play


def test_spotify_search_result_parsing(monkeypatch):
    results = [
        {"title": "Shape of You - song and lyrics by Ed Sheeran | Spotify", "href": "https://open.spotify.com/track/7qiZfU4dY1lWllzX7mPBI3"},
    ]
    unrelated = [{"title": "Lagu Lain - song and lyrics by Siapa | Spotify", "href": "https://open.spotify.com/track/0000000000000000000000"}]

    class FakeDDGS:
        def __init__(self, data): self.data = data
        def __call__(self, timeout=None): return self
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def text(self, q, max_results=5): return self.data

    import ddgs

    monkeypatch.setattr(ddgs, "DDGS", FakeDDGS(results))
    assert REAL_SPOTIFY_TRACK("shape of you") == ("7qiZfU4dY1lWllzX7mPBI3", "Shape of You - Ed Sheeran")
    monkeypatch.setattr(ddgs, "DDGS", FakeDDGS(unrelated))
    assert REAL_SPOTIFY_TRACK("shape of you") is None  # hasil yang tidak nyambung tidak dipakai


@pytest.mark.parametrize("text, query", [
    ("Tar lagu Risk It All by Bruno Mars.", "Risk It All by Bruno Mars"),
    ("Tel lagu Risk It All", "Risk It All"),
])
def test_clipped_play_verb_still_works(text, query):
    assert extract_play_request(text).query == query


@pytest.mark.parametrize("text", ["Tar dulu ya", "Tel aku nanti", "tarik napas"])
def test_clipped_verb_needs_lagu(text):
    assert extract_play_request(text) is None
