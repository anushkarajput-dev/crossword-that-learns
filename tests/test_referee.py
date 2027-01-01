import pytest

from engine.models import to_public
from engine.referee import Game, normalize_guess
from engine.validate import play_errors


def test_opening_misses_end_the_sports_fans_game(sample):
    game = Game(sample, "sports_fan")
    for word_id in ("1D", "3A", "7A"):
        assert not game.submit(word_id, "")
    assert game.over and game.gave_up
    with pytest.raises(ValueError):
        game.submit("2D", "WICKET")
    play = game.result()
    assert len(play.attempts) == 3 and play.words_solved == 0


def test_a_correct_guess_resets_the_streak(sample):
    game = Game(sample, "sports_fan")
    game.submit("1D", "WRONG")
    game.submit("3A", "")
    assert game.submit("2D", " wicket ")
    assert game.streak == 0 and not game.over


def test_giving_up_on_the_last_word_still_counts(sample):
    game = Game(sample, "sports_fan")
    for word_id, guess in [("2D", "WICKET"), ("5D", "MEDAL"), ("1D", "TRAILER"), ("3A", "ALBUM"), ("7A", "ACTOR")]:
        assert game.submit(word_id, guess)
    for word_id in ("8A", "4D", "6D"):
        game.submit(word_id, "")
    play = game.result()
    assert play.gave_up and play.words_solved == 5 and len(play.attempts) == 8


def test_a_word_cannot_be_tried_twice(sample):
    game = Game(sample, "current_affairs_fan")
    game.submit("2D", "WICKET")
    with pytest.raises(ValueError):
        game.submit("2D", "WICKET")


def test_solved_words_reveal_crossing_letters(sample):
    game = Game(sample, "entertainment_fan")
    assert game.pattern("3A") == "....."
    game.submit("1D", "TRAILER")
    assert game.pattern("3A") == "A...."
    game.submit("4D", "NOPE")
    assert game.pattern("3A") == "A...."


def test_three_finished_games_pass_both_checkers(sample, official_check):
    plays = []
    for persona in ("sports_fan", "entertainment_fan", "current_affairs_fan"):
        game = Game(sample, persona)
        for i, word in enumerate(sample.words):
            if game.over:
                break
            game.submit(word.id, word.answer if i % 3 else "")
        plays.append(game.result())
    finished = sample.model_copy(update={"plays": plays})
    assert play_errors(finished) == []
    assert official_check(finished.model_dump()) == []


def test_guesses_are_cleaned_once_before_scoring():
    assert normalize_guess(" tra-iler\n") == "TRAILER"
    assert normalize_guess("") == ""


def test_the_players_view_holds_no_answers(sample):
    marked = sample.model_copy(deep=True)
    for i, word in enumerate(marked.words):
        word.source.title = f"SENTINELTITLE{i}"
        word.source.url = f"https://sentinel.example/{i}"
    text = to_public(marked).model_dump_json()
    assert "SENTINEL" not in text and "sentinel" not in text
    for word in marked.words:
        assert word.answer not in text
    assert set(to_public(marked).model_dump()) == {"puzzle_id", "words"}
