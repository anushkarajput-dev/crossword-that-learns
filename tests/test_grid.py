import random

from engine.grid import Placement, build_layout, count_crossings, find_runs, layout_errors, render, search_layouts
from engine.models import SIZE

POOL = """WICKET TRAILER BUDGET MERGER ACTOR SINGER ALBUM MEDAL KOHLI BUMRAH ASHES INNINGS STUMPS PENALTY ARSENAL
DERBY TENNIS OSCAR BIOPIC SEQUEL NETFLIX CONCERT RAHMAN STREAM TARIFF RUPEE SENSEX STARTUP ELECTION SENATE
TREATY REPO CHIP LAYOFFS IPO SUMMIT MONSOON METRO DRONE ORBIT ISRO VACCINE STRIKE""".split()


def test_sample_grid_reads_back_as_its_words(sample):
    runs = find_runs(sample.grid)
    assert {k: v for k, v in runs.items()} == {w.id: (w.direction, w.row, w.col, w.answer) for w in sample.words}


def test_random_pools_only_ever_give_valid_layouts():
    rng = random.Random(11)
    built = 0
    for _ in range(400):
        pool = rng.sample(POOL, rng.randint(16, 40))
        layout = build_layout(pool, rng)
        if layout is None:
            continue
        built += 1
        assert layout_errors(layout) == []
        assert set(p.answer for p in layout) <= set(pool)
        assert count_crossings(layout) >= 7  # 8 connected words need at least 7 crossings
        grid = render(layout)
        assert len(grid) == SIZE and all(len(row) == SIZE for row in grid)
    assert built >= 20


def test_a_pool_of_sixteen_reliably_fills():
    rng = random.Random(3)
    for _ in range(20):
        assert search_layouts(rng.sample(POOL, 16), rng, attempts=1500, limit=1)


def test_too_few_words_gives_nothing():
    assert build_layout(["CAT", "DOG", "AB"], random.Random(0)) is None


def test_bad_layouts_are_caught():
    side_by_side = [Placement("CAT", 0, 0, "across"), Placement("DOG", 1, 0, "across")]
    assert layout_errors(side_by_side)
    off_board = [Placement("TRAILER", 0, 5, "across")]
    assert layout_errors(off_board)
    extended = [Placement("ACTOR", 0, 0, "across"), Placement("ACTORS", 0, 0, "across")]
    assert layout_errors(extended)
