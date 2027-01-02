import itertools
import math
import random

import pytest

from engine.difficulty import FEATURES, PRIOR_MEAN, PRIOR_SD, WordInfo, features, fit, solve_probability
from engine.forecast import forecast, play_order, puzzle_score, revealed_fraction
from engine.grid import search_layouts
from engine.learner import Observation, initial_policy, learn, log_entry, observations
from engine.models import MISS_LIMITS
from tests.test_grid import POOL

PERSONAS = list(MISS_LIMITS)
TOPICS = ["sports", "entertainment", "current_affairs", "other"]


def _infos(layout, rng):
    return [WordInfo(id=f"w{i}", length=len(p.answer), topic=rng.choice(TOPICS), in_headline=rng.random() < 0.4,
                     directness=rng.choice([-1, 0, 1]), cells=tuple(p.cells())) for i, p in enumerate(layout)]


@pytest.fixture(scope="module")
def layouts():
    rng = random.Random(5)
    return [search_layouts(rng.sample(POOL, 24), rng, attempts=1500, limit=1)[0] for _ in range(6)]


def _brute_force(weights, words, persona):
    """Every one of the 256 hit-or-miss paths, followed by hand."""
    order, limit, dist = play_order(weights, words, persona), MISS_LIMITS[persona], [0.0] * 9
    for path in itertools.product([0, 1], repeat=8):
        mass, solved, streak = 1.0, [], 0
        for i, (word, hit) in enumerate(zip(order, path)):
            if streak >= limit:
                if any(path[i:]):  # count each stopped game once, not once per unused ending
                    mass = 0.0
                break
            p = solve_probability(weights, features(word, persona, revealed_fraction(word, solved)))
            mass *= p if hit else 1 - p
            if hit:
                solved.append(word)
                streak = 0
            else:
                streak += 1
        dist[len(solved)] += mass
    return dist


def test_forecast_matches_brute_force(layouts):
    rng = random.Random(1)
    for layout in layouts[:3]:
        words = _infos(layout, rng)
        for persona in PERSONAS:
            got = forecast(PRIOR_MEAN, words, persona)
            assert got.distribution == pytest.approx(_brute_force(PRIOR_MEAN, words, persona))
            assert sum(got.distribution) == pytest.approx(1)


def test_give_up_rule_lowers_only_the_sports_fans_chance(layouts):
    words = _infos(layouts[0], random.Random(2))
    flat = [math.log(11 / 5), 0, 0, 0, 0, 0, 0]  # every word has an 11 in 16 chance
    chances = {p: forecast(flat, words, p).on_target for p in PERSONAS}
    assert chances["sports_fan"] == pytest.approx(0.527779, abs=1e-6)
    assert chances["entertainment_fan"] == pytest.approx(0.551215, abs=1e-6)
    assert chances["current_affairs_fan"] == pytest.approx(0.551215, abs=1e-6)
    mean, weakest = puzzle_score(flat, words)
    assert weakest == pytest.approx(chances["sports_fan"]) and mean > weakest


def test_missing_an_unread_word_does_not_touch_the_headline_weight():
    unread_body_word = [1, 0, 0, 0, 0, 0, 0]
    weights = dict(zip(FEATURES, fit([unread_body_word] * 3, [False] * 3, PRIOR_MEAN, PRIOR_SD)))
    prior = dict(zip(FEATURES, PRIOR_MEAN))
    assert weights["in_headline"] == pytest.approx(prior["in_headline"])
    assert weights["baseline"] < prior["baseline"]


def test_no_data_means_no_change():
    assert fit([], [], PRIOR_MEAN, PRIOR_SD) == PRIOR_MEAN
    assert learn(initial_policy(), []).weights == initial_policy().weights


def test_observations_come_only_from_words_actually_tried(sample):
    words = {w.id: WordInfo(w.id, len(w.answer), w.topic, True, 0, tuple(w.cells())) for w in sample.words}
    sports = sample.plays[0]
    rows = observations(sample, sports, words)
    assert [r.solved for r in rows] == [True] * 5 + [False] * 3
    assert rows[0].x[FEATURES.index("letters_revealed")] == 0
    assert rows[3].x[FEATURES.index("letters_revealed")] == pytest.approx(2 / 5)  # ALBUM crosses TRAILER and MEDAL, both solved
    cut_short = sports.model_copy(update={"attempts": sports.attempts[:2]})
    assert len(observations(sample, cut_short, words)) == 2
    assert len(observations(sample, sports, words, faults=frozenset({"8A"}))) == 7


def _simulate(truth, words, persona, rng):
    """A made-up player with hidden abilities, following the real rules."""
    order = sorted(words, key=lambda w: -solve_probability(truth, features(w, persona, 0)) + rng.gauss(0, 0.1))
    solved, streak, rows = [], 0, []
    for word in order:
        if streak >= MISS_LIMITS[persona]:
            break
        x = features(word, persona, revealed_fraction(word, solved))
        hit = rng.random() < solve_probability(truth, x)
        rows.append(Observation(persona, word.id, x, hit))
        if hit:
            solved.append(word)
            streak = 0
        else:
            streak += 1
    return rows


def test_five_rounds_teach_the_model_about_a_hidden_player(layouts):
    rng = random.Random(9)
    before, after = [], []
    for _ in range(40):
        truth = [m + rng.gauss(0, 1) * s for m, s in zip(PRIOR_MEAN, PRIOR_SD)]
        policy, history = initial_policy(), []
        for _ in range(5):
            words = _infos(rng.choice(layouts), rng)
            for persona in PERSONAS:
                history += _simulate(truth, words, persona, rng)
            policy = learn(policy, history)
        assert policy.version == 5 and policy.attempts_learned_from == len(history) <= 120
        fresh = [r for _ in range(5) for p in PERSONAS for r in _simulate(truth, _infos(rng.choice(layouts), rng), p, rng)]
        for weights, errors in ((PRIOR_MEAN, before), (policy.weight_list(), after)):
            errors.append(sum((solve_probability(weights, r.x) - solve_probability(truth, r.x)) ** 2 for r in fresh) / len(fresh))
    print(f"\nforecast error on unseen games: before {sum(before)/40:.4f}, after five rounds {sum(after)/40:.4f}")
    assert sum(after) < 0.6 * sum(before)


def test_log_entry_and_policy_files(tmp_path, sample):
    words = [WordInfo(w.id, len(w.answer), w.topic, True, 0, tuple(w.cells())) for w in sample.words]
    old = initial_policy()
    locked = {p: forecast(old.weight_list(), words, p) for p in PERSONAS}
    history = [o for play in sample.plays for o in observations(sample, play, {w.id: w for w in words})]
    new = learn(old, history)
    entry = log_entry(1, sample.news_date, old, new, locked, sample.plays, len(history), "a91f")
    assert "## Round 1" in entry and "sports_fan" in entry and "Biggest lesson" in entry
    assert type(new).load(new.save(tmp_path)) == new
