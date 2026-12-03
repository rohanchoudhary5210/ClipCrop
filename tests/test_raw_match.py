"""Script lines → takes in the recording. The last take is the default; edges never cut into a neighbour."""

from core.raw.match import Take, caption_words, find_takes, match_script, normalize, pick, span
from core.raw.transcribe import Word


def W(*ts):
    return [Word(t, i * 0.5, i * 0.5 + 0.4) for i, t in enumerate(ts)]


def test_repeated_line_gives_two_takes_last_is_default():
    words = W("mcp", "ek", "standard", "plug", "hai", "umm", "mcp", "ek", "standard", "plug", "hai")
    takes = find_takes("MCP ek standard plug hai.", words)
    assert [(t.first, t.last) for t in takes] == [(0, 4), (6, 10)]
    assert pick(takes, None) == takes[1] and pick(takes, 7) == takes[1] and pick(takes, 0) == takes[0]
    assert pick([], None) is None


def test_missing_line_has_no_takes():
    assert find_takes("Security ke liye OAuth login", W("mcp", "ek", "plug")) == []


def test_spelling_variants_match():
    words = W("ye", "nahin", "karta", "sirf", "read")
    assert find_takes("Ye nahi karta sirf read", words)[0].score >= 0.99


def test_partial_take_below_threshold_is_ignored():
    assert find_takes("one two three four five six seven eight nine ten", W("one", "two", "three")) == []


def test_a_fumbled_word_still_matches():
    words = W("mcp", "ek", "standerd", "plug", "hai")
    assert [(t.first, t.last) for t in find_takes("MCP ek standard plug hai", words)] == [(0, 4)]


def test_span_pads_but_never_crosses_neighbours():
    words = [Word("a", 0.0, 0.4), Word("b", 0.45, 0.9), Word("c", 0.95, 1.3)]
    take = Take(1, 1, 0.45, 0.9, 1.0)
    assert span(take, words) == (0.4, 0.95)
    assert span(take, words, nudge_in=-0.1, nudge_out=0.1) == (0.4, 0.95)
    assert span(Take(0, 0, 0.0, 0.4, 1.0), words) == (0.0, 0.45)
    assert span(Take(2, 2, 0.95, 1.3, 1.0), words) == (0.9, 1.38)


def test_nudges_move_edges_inside_the_gap():
    words = [Word("a", 0.0, 0.4), Word("b", 1.0, 1.4), Word("c", 2.0, 2.4)]
    s, e = span(Take(1, 1, 1.0, 1.4, 1.0), words, nudge_in=-0.1, nudge_out=0.2)
    assert (round(s, 2), round(e, 2)) == (0.82, 1.68)


def test_match_script_one_list_per_part():
    words = W("hook", "line", "here", "aur", "cta", "follow")
    result = match_script(["hook line here", "missing words entirely", "cta follow"], words)
    assert [len(r) for r in result] == [1, 0, 1]


def test_normalize():
    assert normalize("Nahin, MCP!") == ["nahi", "mcp"]
    assert normalize("aaj") == normalize("aj")
    assert normalize("theek") == normalize("thik")


def test_hyphenated_words_match_their_joined_spelling():
    assert normalize("bilkul USB-C jaisa") == normalize("bilkul USBC jaisa")


def test_unheard_first_word_reaches_back_into_the_silence():
    # Whisper missed "MCP": the take must not start exactly at "ek", or the spoken "MCP" is cut off
    words = [Word("hai", 0.0, 0.4), Word("ek", 2.0, 2.3), Word("standard", 2.4, 2.9), Word("plug", 3.0, 3.3),
             Word("hai", 3.4, 3.7), Word("koi", 5.5, 5.8)]
    take = find_takes("MCP ek standard plug hai", words)[0]
    assert take.start == 1.0  # one second back, still after the previous word
    assert take.end == 3.7  # the last word was heard: no stretch
    tail = find_takes("ek standard plug hai bas", words)[0]
    assert tail.end == 4.7
    near = [Word("x", 0.0, 1.7)] + words[1:]
    assert find_takes("MCP ek standard plug hai", near)[0].start == 1.7  # never into the previous word


def test_misheard_first_word_is_taken_in():
    # Whisper wrote "NCP" for "MCP": that word belongs to the take, or the cut drops it
    words = [Word("hai", 0.0, 0.4), Word("NCP", 1.3, 2.0), Word("ek", 2.0, 2.3), Word("standard", 2.4, 2.9),
             Word("plug", 3.0, 3.3), Word("hai", 3.4, 3.7)]
    take = find_takes("MCP ek standard plug hai", words)[0]
    assert (take.first, take.start) == (1, 1.3)
    far = [Word("hai", 0.0, 0.4), Word("NCP", 0.6, 0.9)] + words[2:]
    assert find_takes("MCP ek standard plug hai", far)[0].first == 2  # more than a second away: not taken in


def test_captions_use_script_spelling():
    from core.raw.match import caption_words

    words = [Word("NCP", 1.0, 1.4), Word("ek", 1.5, 1.7), Word("standerd", 1.8, 2.2), Word("plug", 2.3, 2.6)]
    take = find_takes("MCP ek standard plug", words)[0]
    got = caption_words("MCP ek standard plug", take, words)
    assert got == [Word("MCP", 1.0, 1.4), Word("ek", 1.5, 1.7), Word("standard", 1.8, 2.2), Word("plug", 2.3, 2.6)]


def test_unheard_script_words_share_the_gap():
    from core.raw.match import caption_words

    words = [Word("one", 0.0, 0.4), Word("four", 1.0, 1.4)]
    take = Take(0, 1, 0.0, 1.4, 0.5)
    got = caption_words("one two three four", take, words)
    assert [w.text for w in got] == ["one", "two", "three", "four"]
    assert (got[1].start, got[2].end) == (0.4, 1.0) and got[1].end == got[2].start == 0.7


def test_default_take_is_not_another_lines_speech():
    # review I2: "ye kya hai" also fits inside line 2's "ye kaam kya karta hai"; that is line 2's take, not the hook's
    said = "ye kya hai ye kaam kya karta hai".split()
    words = [Word(w, i * 0.5, i * 0.5 + 0.4) for i, w in enumerate(said)]
    hook, line = match_script(["Ye kya hai?", "Ye kaam kya karta hai"], words)
    assert [(t.first, t.last) for t in hook] == [(0, 2)]
    assert [(t.first, t.last) for t in line] == [(3, 7)]


def test_devanagari_script_matches_romanized_transcript():
    # review I3: Whisper's words are romanized; a Devanagari script line must be romanized before matching
    from core.raw.transcribe import romanize
    line = "ये क्या है"
    words = [Word(w, i * 0.5, i * 0.5 + 0.4) for i, w in enumerate(romanize(line).split())]
    take = find_takes(line, words)[-1]
    assert (take.first, take.last) == (0, 2)
    assert [w.text for w in caption_words(line, take, words)] == line.split()  # captions keep the script's spelling
